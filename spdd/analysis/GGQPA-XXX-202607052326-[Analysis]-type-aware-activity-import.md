# SPDD Analysis: Type-Aware Activity Import (Multi-Sport Expansion — Stage 1)

## Original Business Requirement

> implement stage 1 TDD-first

**Context (as established in the preceding design conversation):** The project (`runalytics`) is
today a running-only analytics tool. The agreed roadmap to grow it into a broader "fitness centre"
(multiple training modalities — runs, HYROX, strength, mobility — plus body metrics and nutrition)
has **Stage 1** as its foundation and first shippable increment:

> **Stage 1 — "Capture the type on import."** Stop discarding Strava's `sport_type`; introduce an
> `ActivityType` concept; broaden the run-only fetch into an all-types fetch so the local store
> becomes a faithful multi-sport archive. Existing run analytics keep working by filtering to
> `type == RUN`. Small, safe, non-breaking, and the unlock for every later stage. Full aggregate
> generalisation (`Run → Activity`, `RunId → ActivityId`) is deliberately deferred to Stage 2.

Delivery constraint: **TDD-first**, per the repository's testing discipline (tests co-located,
written before implementation, mypy strict + ruff clean).

---

## Domain Concept Identification

### Existing Concepts (from codebase)

- **RemoteActivity** (`domain/models.py`): provider-agnostic carrier of one fetched activity as
  opaque `raw_json` + `external_id` + `start_time`. Already sport-neutral — the command side moves
  it fetch→store without parsing provider shapes. **No change of meaning needed for Stage 1.**
- **Run / RunId** (`domain/models.py`): the read/analytics aggregate. Hardcodes running metrics
  (`distance_km`, `avg_pace_min_km`, `elevation_gain_m`). **Untouched in Stage 1** — generalisation
  is Stage 2.
- **RemoteActivitySource** (outbound port): currently exposes a **run-only** fetch
  (`fetch_run_activities`). This is the primary seam Stage 1 opens.
- **ActivityStore** (outbound port): persists raw payloads keyed by `external_id`; already
  sport-neutral (stores bytes, not runs). **No change needed** — it faithfully keeps `sport_type`
  because the raw Strava JSON already contains it.
- **StravaApiClient** (adapter): fetches `/athlete/activities` (all types) then **filters to runs**
  via `_is_run` before the per-activity streams fetch. The type discriminator is present in the
  summary payload and is currently used only to *discard* non-runs.
- **StravaJsonActivitySource** (adapter): reads every stored `*.json` and maps each to a `Run`,
  regardless of type. Today this is safe only because the store contains runs exclusively.
- **strava_mapper.to_run** (pure): maps a bundle to a `Run` and **ignores `sport_type` entirely**.

### New Concepts Required

- **ActivityType**: a provider-agnostic classification of a training session
  (e.g. RUN, STRENGTH, HYROX/functional, MOBILITY, and an explicit catch-all for unrecognised
  types). Belongs in the **domain** as a first-class concept — it is the vocabulary every later
  stage keys off.
- **Provider-vocabulary mapping (Strava `sport_type`/`type` → ActivityType)**: the knowledge that
  Strava's `"WeightTraining"`, `"Workout"`, `"Crossfit"`, `"Yoga"`, `"Run"`, etc. map onto the
  domain's `ActivityType`. This is **Strava-specific knowledge** and must live on the **adapter
  side of the dependency boundary**, not in the domain — the domain must not learn Strava's strings.

### Key Business Rules

- **Faithful archive**: an import must persist activities of *all* types the athlete records, not
  just runs — the store is the source of truth for the whole fitness centre. (Governs: import
  command, RemoteActivitySource, StravaApiClient.)
- **Run analytics invariance**: `runs`, `recommend`, and `pace` output must be **byte-for-byte
  unchanged** by Stage 1 — they continue to analyse runs only. (Governs: Run read path,
  RecommendationService, RunRecommendations.)
- **Idempotency & incrementality preserved**: import stays keyed by `external_id` and incremental
  by latest-stored `start_time`; re-import never duplicates. (Governs: ImportService, ActivityStore.)
- **Dependency rule**: domain gains the `ActivityType` concept but no Strava strings and no new
  third-party dependency; the provider→type mapping stays in the adapter. (Governs: domain purity.)
- **Every activity is classifiable**: an unrecognised Strava type must resolve to an explicit
  catch-all, never crash the import. (Governs: the mapping.)

---

## Strategic Approach

### Solution Direction

Open the **outbound-fetch seam only**, keeping the read/analytics model frozen:

1. Introduce `ActivityType` in the domain as the shared vocabulary.
2. Generalise the **outbound port** from "fetch runs" to "fetch activities" (all types, or a
   caller-chosen set), and update the Strava adapter to classify rather than discard — replacing the
   `_is_run` gate with a provider→`ActivityType` mapping that lives on the adapter side.
3. Leave the **store untouched** — the raw Strava JSON already carries `sport_type`, so a faithful
   store automatically becomes a multi-sport archive the moment the fetch stops filtering.
4. Keep the **read side run-only** by having the JSON read-source classify each stored payload and
   **retain only RUN** when producing `Run`s, so all downstream analytics are provably unaffected.

Data-flow direction: `Strava summaries (all types) → classify on adapter → bundle+store all →
[read side] filter to RUN → Run → existing analytics`. The command (write) side broadens; the query
(read) side narrows back to runs — CQS boundaries stay intact.

### Key Design Decisions

- **Where classification lives** → *ActivityType enum in the domain; the Strava-string→enum mapping
  in the adapter.* Trade-off: a single central enum vs. keeping provider vocabulary out of the core.
  Recommendation: split them — the concept is domain, the Strava dialect is adapter. This is the
  only option that honours the dependency rule while still giving every layer a shared type.

- **Fetch all types vs. a configurable subset** → *fetch all, classify all, store all; filter on
  read.* Trade-off: simplicity and a complete archive vs. more Strava API calls and disk. Recommend
  "fetch all" — a faithful archive is the whole point of Stage 1, and read-side filtering keeps
  analytics safe. A caller-supplied type filter can be added later without breaking the port.

- **Streams fetch for non-cardio types** → *skip the per-activity streams call for types that have
  no meaningful stream (strength, yoga, generic workout); keep it for cardio.* Trade-off: a little
  adapter branching vs. a large reduction in API calls and 429 risk. Recommend skipping — strength/
  mobility sessions carry no GPS/velocity/distance stream, so the call returns near-empty data at
  full rate-limit cost. This materially de-risks a `--full` backfill.

- **Keep `Run`/`RunId` names in Stage 1** → *yes; defer the rename to Stage 2.* Trade-off: a brief
  period where the read model is still run-named vs. a large mechanical rename bundled into Stage 1.
  Recommend deferring — Stage 1 stays small, reviewable, and non-breaking; the rename is its own
  test-green commit later.

### Alternatives Considered

- **Generalise the read aggregate (`Run → Activity`) now, in Stage 1** — rejected: large blast
  radius (`RunId`, `PaceBands`, `PacePlan`, `RunRecommendations`, every adapter and CLI command),
  turns a safe increment into a risky rewrite, and delivers no user-visible value until later stages
  consume non-run data. This is Stage 2 by design.
- **Filter by type at fetch time using a configurable set (default RUN)** — rejected as the Stage 1
  default: it would leave the store run-only and postpone the actual archive value, defeating the
  purpose. Kept available as a *future* optional narrowing, not the default behaviour.
- **Parse and normalise non-run metrics into the store now** — rejected: metric modelling per
  modality is Stage 3; Stage 1 only needs the store to *hold* the raw payloads and the type to be
  *recoverable*.

---

## Risk & Gap Analysis

### Requirement Ambiguities

- **Type taxonomy granularity**: how many `ActivityType` values does Stage 1 commit to? The athlete
  does runs, HYROX, stretching, and strength, but Strava may log these under overlapping labels.
  Needs a decided, minimal enum with an explicit catch-all — resolved in REASONS Canvas.
- **HYROX labelling**: Strava has no "HYROX" sport_type; the athlete's HYROX sessions are likely
  recorded as `Workout`, `Crossfit`, or `HighIntensityIntervalTraining`. Which Strava label(s) map
  to the functional/HYROX `ActivityType` must be pinned down (ideally by inspecting the athlete's
  own stored history).
- **Does Stage 1 re-import history now?** Incremental import (`since = latest stored`) will **not**
  pick up *older* non-run activities — only a `--full` backfill will. Whether Stage 1 includes
  running that backfill is a scope question to confirm.

### Edge Cases

- **Unrecognised / future Strava sport_type**: must resolve to the catch-all and never break the
  import.
- **`type` vs `sport_type` divergence**: Strava exposes both (the newer `sport_type` is more
  granular). The mapping must prefer `sport_type` and fall back to `type`, mirroring the existing
  `_is_run` which already checks both.
- **Non-run activity with empty/absent streams**: must map/store cleanly (no crash) even though
  Stage 1 does not surface it to the domain.
- **Mixed-type page from Strava**: a single `/athlete/activities` page interleaves types; the
  adapter must classify per-item, not per-page.
- **Existing 338-run store**: after broadening, these must remain valid and unchanged; the read side
  must still yield exactly the same runs.

### Technical Risks

- **Rate limiting (429)**: broadening the fetch multiplies the per-activity streams calls across a
  multi-year archive; a `--full` backfill could hit Strava's rate limit. Mitigation direction: skip
  streams for non-cardio types (see design decision), rely on the existing 429 handling, and treat
  full backfill as an explicit, resumable operation.
- **Read-side correctness**: the `Run` read path currently assumes every stored JSON is a run.
  Once the store is mixed, it **must** filter by type or it will attempt to map strength/yoga
  payloads as runs. This is the single highest-risk change and the AC that most needs a test.
- **Domain purity regression**: accidentally importing Strava's string vocabulary into the domain
  while adding `ActivityType`. Mitigation: enum in domain, mapping in adapter; enforced by mypy
  strict and a review check.
- **Store schema stability**: no store change is required (raw JSON already holds `sport_type`);
  the risk is *assuming* one is needed and over-engineering. Mitigation: verify the raw payload
  retains `sport_type` and keep the store untouched.

### Acceptance Criteria Coverage

| AC# | Description | Addressable? | Gaps/Notes |
|-----|-------------|--------------|------------|
| 1 | Import fetches and persists activities of **all** types (not just runs) into the store | Yes | Depends on generalising the outbound fetch; store needs no change |
| 2 | Each stored activity's **type is recoverable** via an `ActivityType` classification | Yes | Requires the domain enum + adapter-side Strava mapping incl. catch-all |
| 3 | `runs` / `recommend` / `pace` output is **unchanged** (run-only analytics preserved) | Yes | Hinges on read-side type filtering — the key regression test |
| 4 | Import remains **idempotent & incremental** (keyed by id, `since` latest) | Yes | Behaviour preserved; note historical non-runs need a `--full` backfill |
| 5 | **Domain purity** preserved: `ActivityType` in domain, Strava strings in adapter, no new deps | Yes | Enforced by dependency rule + mypy strict |
| 6 | Delivered **TDD-first**: failing tests first, mypy strict & ruff clean, adapter tests use stubbed `urlopen`/inline JSON (never network) | Yes | Matches existing test conventions; classifier + read-filter + mixed-type fetch are the core new tests |
| 7 | HYROX / functional Strava label(s) correctly classified | **Partial** | Blocked on the taxonomy/labelling ambiguity above — confirm the athlete's actual Strava labels before finalising the mapping |
