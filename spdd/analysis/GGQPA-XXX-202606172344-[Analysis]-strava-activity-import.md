# SPDD Analysis: Strava Activity Import via CLI

## Original Business Requirement

> I'd like to have Strava records imported via a CLI command. Context: this is the runalytics project (Python, hexagonal architecture, DDD/CQS/TDD, consistent with ../musikbox). Today runs are loaded from local Strava-exported *_run.fit files in ./data via the ActivitySource port (FitActivitySource adapter). I want to add the ability to pull activities directly from the Strava API (OAuth2, /athlete/activities + /activities/{id}/streams) as an alternative ActivitySource, surfaced through a CLI command (e.g. an import/sync command). Streams include cadence and watts (richer than the FIT export). Goal: stop manually downloading FIT files.

## Domain Concept Identification

### Existing Concepts (from codebase)

- **Run**: A completed run — summary scalars plus a per-second `track`. The unit of analysis every downstream feature consumes. Produced today only by `FitActivitySource`.
- **TrackPoint**: One per-second sample (timestamp, distance, speed, heart_rate, power, altitude, lat/long). Has `power` but **no cadence** field today — relevant because Strava streams expose cadence.
- **ActivitySource (port)**: The single inbound contract — `load() -> list[Run]`, ordered oldest→newest. The seam the requirement explicitly targets ("an alternative ActivitySource").
- **FitActivitySource / FakeActivitySource**: The real and test adapters behind the port. Establish the convention a Strava adapter must follow.
- **RecommendationService**: The CQS **query** side over `ActivitySource`. Today the system is read-only — no command/write side exists yet.
- **App / bootstrap.create_app(data_dir)**: The single wiring point that chooses the concrete source. Currently hardwires `FitActivitySource`.
- **RunId**: Domain-owned value object (UUID on construction) — relevant to identity/dedup of imported activities.

### New Concepts Required

- **Remote activity provider (Strava)**: An external system of record for activities, accessed over HTTP under OAuth2. Conceptually a second `ActivitySource`, but one with authentication, rate limits, and network failure modes the local FIT source never had.
- **Provider credentials / token lifecycle**: Client identity (client id/secret), a long-lived refresh token, and short-lived access tokens with expiry. A brand-new authentication concept; no auth or secrets handling exists in the codebase today.
- **Import / Sync operation**: A **command** (side-effecting: network fetch, and likely local persistence) — distinct from the existing read-only queries. This is the first write-side concept in an otherwise query-only CQS system.
- **Local activity store (cache)**: An on-disk persistence of imported activities so analysis stays a fast, offline, repeatable query and API calls are minimized. Relates to the existing `./data` directory convention.
- **Configuration / secrets source**: Where credentials live (env / a config file under the user's home), kept out of git — mirrors musikbox's central config + `.env` convention.
- **Cadence (and richer stream fields)**: A new optional dimension on `TrackPoint`, motivated by Strava streams carrying cadence/watts that the FIT export drops.

### Key Business Rules

- **Domain purity**: HTTP, OAuth, and Strava-specific shapes must live only in the adapter/infra layer. `domain/` and `services/` must not gain a network or third-party dependency (dependency rule: domain ← services ← adapters/cli).
- **Port contract preservation**: Any Strava source must satisfy `load() -> list[Run]` sorted oldest→newest, returning the same `Run`/`TrackPoint` shape, so all downstream features keep working unchanged.
- **Runs only**: Consistent with the existing `_run` discriminator, only running activities are in scope; other Strava activity types are filtered out.
- **Own data only**: Single-user, personal scope — only the authenticated athlete's own activities.
- **Idempotency**: Re-running import must not create duplicates — activities are identified by a stable key (Strava activity id).
- **Secret safety**: Credentials and tokens are never committed; they live outside the repo or in already-ignored locations.
- **CQS separation**: The import (command) path and the analysis (query) path stay separate — no method both fetches/writes and answers a query.

## Strategic Approach

### Solution Direction

- Introduce a **new adapter** behind the existing `ActivitySource` port for Strava, leaving `domain/` and `services/` (the query side) untouched — this is the payoff of the port abstraction and keeps the architecture consistent.
- Treat **import as a command** (the first write-side use case) that fetches from Strava and **persists activities into the local store**, after which the existing analysis reads from local data exactly as today. This decouples "get the data" from "analyze the data", keeps recommendations fast/offline/deterministic, and respects rate limits. It mirrors musikbox's *download → store → analyze* shape (a `DownloadService` writes; query services read).
- Surface it as a **CLI command** (e.g. `import`/`sync`) wired through `bootstrap`, alongside the existing `runs`/`recommend`/`pace` commands; all Strava/OAuth I/O stays in the adapter, all presentation in the CLI.
- General data flow: `CLI import → command service → Strava adapter (OAuth + /athlete/activities + /activities/{id}/streams) → map to Run/TrackPoint → persist to local store`; then unchanged: `CLI query → RecommendationService → ActivitySource(local) → Run`.
- **Additively extend** `TrackPoint` with an optional `cadence` field so the richer Strava streams are captured without breaking the FIT adapter (which leaves it `None`).

### Key Design Decisions

- **Live read-through vs. import-and-persist**: A read-through `StravaActivitySource.load()` keeps everything a pure query (no write side) but is slow, network-bound, and hammers rate limits on every `recommend`/`pace` call. Import-and-persist adds a command/write path but gives offline, fast, deterministic analysis and one-time API cost. → **Recommend import-and-persist**, accepting the introduction of a clean command side, because the requirement says "import" (implying a durable pull) and the whole downstream system is built around reading local data.
- **Where imported data lands / persistence format**: Options are (a) synthesize FIT files into `./data` (maximally consistent with today, but writing valid FIT is hard and lossy), (b) store raw Strava JSON in a cache dir read by a new local adapter, or (c) persist a serialized domain snapshot. → **Recommend (b) raw JSON + a local-cache `ActivitySource`**: faithful to the source, easy to re-map as the model evolves, avoids fragile FIT authoring. Final choice deferred to REASONS Canvas.
- **HTTP client dependency**: stdlib `urllib` (zero new deps, more boilerplate) vs `requests`/`httpx` (ergonomic, ubiquitous). → Lean **stdlib `urllib`** to keep the dependency surface minimal and the domain pure, unless OAuth ergonomics justify a small library; decided in REASONS Canvas.
- **Credentials & token handling**: A central config (client id/secret + refresh token from env / a home-dir config file) with access-token refresh handled inside the infra layer — consistent with musikbox's config-from-`.env` pattern. Tokens cached with expiry; refresh on demand.
- **Source selection (FIT vs Strava)**: Keep both — local store remains the analysis source of truth; Strava is an importer that feeds it. `bootstrap` wires the importer when credentials are present. Avoids a hard cutover and keeps existing FIT files usable.
- **Incremental vs full sync**: Support fetching only activities newer than the latest already stored (idempotent, cheap), with a full/backfill option. Reduces API usage and respects rate limits.

### Alternatives Considered

- **Replace FIT entirely with live Strava reads**: Rejected — couples every analysis query to the network and rate limits, loses offline use, and discards the working local-data pipeline.
- **Strava webhooks / push subscription**: Rejected for now — requires a publicly reachable endpoint and background service; overkill for a single-user local CLI. On-demand pull is sufficient.
- **Writing synthesized FIT files into `./data`**: Rejected as the primary path — encoding valid FIT is complex and would lose the very stream richness (cadence/watts) that motivates the feature.

## Risk & Gap Analysis

### Requirement Ambiguities

- **"Import" semantics**: Does it mean a durable one-time/periodic pull into local storage, or a live read-through each run? (Strategic recommendation: persist; needs confirmation.)
- **OAuth onboarding flow**: How is the one-time authorization performed — manual paste of an auth code, a local redirect/loopback server, or device flow? Where is the resulting refresh token stored?
- **FIT coexistence**: Should Strava replace the FIT workflow or run alongside it? (Recommendation: alongside.)
- **Scope of a sync**: All-time backfill vs incremental-since-last vs explicit date range; per-activity vs bulk.
- **Identity/dedup key**: Confirm Strava activity id as the dedup key and how it reconciles with the existing `YYYY_MM_DD_HHMM_run.fit` naming (note: a recently added file `2026_06_17_run.fit` lacks the `HHMM` segment — the current naming scheme is already fragile for same-day identity).

### Edge Cases

- **Token expired / refresh fails / authorization revoked**: Must fail clearly without corrupting the local store.
- **Rate limit (HTTP 429) mid-import**: Partial import must be safe and resumable; surface remaining quota.
- **Activities lacking streams**: Treadmill/manual entries may have no GPS, no per-second stream, or no HR/cadence — must map to a valid `Run` with `None`s, consistent with the sparse-data handling already in the domain.
- **Pagination**: `/athlete/activities` is paged; large histories need correct paging, not a silent first-page-only import.
- **Non-run activities**: Rides/swims/walks must be filtered to preserve the runs-only invariant.
- **Cadence unit semantics**: Strava running cadence is commonly reported per-leg (≈ steps-per-minute ÷ 2); needs a defined convention before it feeds any analysis, to avoid a 2× error.
- **Same-day / back-to-back runs**: Already exercised by current data (two runs on 2026-06-14); identity must not collide.
- **Offline / network failure**: Import fails gracefully; analysis over already-stored data is unaffected.
- **Clock/timezone**: Strava timestamps (UTC + offset) vs the naive datetimes the FIT path produces — consistency needed for correct ordering and dating.

### Technical Risks

- **Introducing the first write/command path** into a query-only CQS codebase: must preserve command/query separation and not leak persistence into `RecommendationService`. Mitigation: a dedicated command service + clear store boundary.
- **Domain purity erosion**: risk of HTTP/OAuth/Strava shapes leaking inward. Mitigation: confine all of it to the adapter; map to domain models at the boundary; no new deps in `domain/`/`services/`.
- **Secrets management**: client secret + refresh token must never be committed and should have sane file permissions. Mitigation: env / home-dir config, gitignored; document setup.
- **External API instability / policy**: Strava's API terms and app-approval/rate-limit policies have tightened; personal single-user use remains supported but app registration is a prerequisite and limits apply. Mitigation: incremental sync + local cache to minimize calls.
- **Testing without the network**: HTTP adapter must be testable via recorded/mocked responses; domain and service tests stay pure (ports mocked, `FakeActivitySource` unchanged). Mitigation: keep the HTTP boundary thin and injected.
- **Model evolution coupling**: adding `cadence` touches the shared `TrackPoint`; must stay additive/optional so the FIT adapter and all existing tests remain valid.

### Acceptance Criteria Coverage

No explicit acceptance criteria were provided; the following are **derived** from the requirement and assessed against the recommended approach.

| AC# | Description | Addressable? | Gaps/Notes |
|-----|-------------|--------------|------------|
| 1 | A CLI command imports/syncs Strava activities | Yes | Command name and incremental-vs-full behavior to be fixed in REASONS Canvas |
| 2 | Imported runs flow into existing `runs`/`recommend`/`pace` via the `ActivitySource` port | Yes | Requires local store + local-cache source; domain/services unchanged |
| 3 | OAuth2 with access-token refresh; secrets never committed | Partial | One-time authorization flow and token storage location unresolved (ambiguity above) |
| 4 | Only running activities are imported | Yes | Filter on Strava sport type; preserves runs-only invariant |
| 5 | Per-second streams captured, including cadence and watts | Partial | Needs additive `cadence` on `TrackPoint`; cadence unit convention must be settled |
| 6 | No manual FIT download required | Yes | Achieved once import persists to the local store |
| 7 | Re-running import is idempotent (no duplicates) | Partial | Depends on confirming activity-id dedup key and reconciling with FIT naming |
| 8 | Hexagonal/DDD/CQS preserved (domain & query services untouched) | Yes | New code confined to a new adapter, a command service, config, and CLI |
