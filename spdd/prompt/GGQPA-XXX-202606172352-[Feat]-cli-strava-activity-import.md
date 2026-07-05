# Strava Activity Import via CLI

## Requirements

Implement a CLI-driven import that pulls the athlete's own running activities from the Strava API and persists them locally, so the existing analysis (`runs`, `recommend`, `pace`) can run over Strava data without manually downloading FIT files. Authenticate via OAuth2 with on-demand access-token refresh; fetch per-second streams (including cadence and watts that the FIT export drops); store activities faithfully as raw JSON keyed by Strava activity id; and keep the import idempotent and incremental. Preserve the hexagonal architecture: all HTTP/OAuth/JSON-shape knowledge lives in adapters; `domain/` and the query-side services stay pure and untouched.

## Entities

```mermaid
classDiagram
direction TB

class TrackPoint {
    +datetime timestamp
    +float|None distance_m
    +float|None speed_mps
    +int|None heart_rate
    +int|None power
    +float|None altitude_m
    +float|None latitude
    +float|None longitude
    +int|None cadence
}

class Run {
    +RunId id
    +str source
    +datetime start_time
    +float distance_km
    +float duration_seconds
    +float|None avg_pace_min_km
    +float|None avg_heart_rate
    +float|None max_heart_rate
    +float|None avg_power
    +float elevation_gain_m
    +float|None calories
    +list~TrackPoint~ track
}

class RemoteActivity {
    +str external_id
    +datetime start_time
    +str raw_json
}

class ImportResult {
    +int fetched
    +int imported
    +int skipped
}

class TrackSummary {
    +float|None avg_pace_min_km
    +float|None avg_heart_rate
    +float|None max_heart_rate
    +float|None avg_power
    +float elevation_gain_m
}

class StravaConfig {
    +str client_id
    +str client_secret
    +str refresh_token
}

class ActivitySource {
    <<interface>>
    +load() list~Run~
}

class RemoteActivitySource {
    <<interface>>
    +fetch_run_activities(since) list~RemoteActivity~
}

class ActivityStore {
    <<interface>>
    +save(external_id, raw_json) None
    +existing_ids() set~str~
    +latest_start_time() datetime|None
}

class StravaApiClient
class JsonActivityStore
class StravaJsonActivitySource
class ImportService

Run "1" *-- "many" TrackPoint : contains
StravaApiClient ..|> RemoteActivitySource : implements
JsonActivityStore ..|> ActivityStore : implements
StravaJsonActivitySource ..|> ActivitySource : implements
ImportService --> RemoteActivitySource : fetches via
ImportService --> ActivityStore : persists via
RemoteActivity --> Run : mapped to (by mapper)
StravaApiClient --> StravaConfig : authenticates with
StravaApiClient --> RemoteActivity : produces
StravaJsonActivitySource --> Run : reads & maps to
TrackSummary --> Run : aggregates into (via summarize_track)
```

## Approach

1. **Architecture (hexagonal extension)**:
   - Add Strava as **adapters only**; the existing `ActivitySource` port, `RecommendationService` (query), and all `domain/` code remain unchanged except one additive field on `TrackPoint`.
   - Two new **outbound ports**: `RemoteActivitySource` (fetch from a remote provider) and `ActivityStore` (persist/inspect the local store). One new **inbound read adapter** `StravaJsonActivitySource` implementing the existing `ActivitySource` port over the JSON store.
   - Dependency rule preserved: `domain ← services ← adapters/cli`. No `urllib`, `json`, or OAuth imports anywhere under `domain/` or `services/`.

2. **CQS (introduce the command side)**:
   - Importing is the project's first **command**. Add `ImportService` (services/) that orchestrates fetch → dedup → persist and returns an `ImportResult` acknowledgement. Keep it strictly separate from the read-only `RecommendationService`.
   - Reading stays a pure query: analysis loads `Run`s from whichever `ActivitySource` `bootstrap` wired.

3. **Data flow**:
   - `runalytics auth` → exchange a pasted authorization code for a refresh token, persist `StravaConfig` to a gitignored home-dir config file.
   - `runalytics import [--full]` → `ImportService` asks `RemoteActivitySource.fetch_run_activities(since)`; `since` = `ActivityStore.latest_start_time()` for incremental, `None` for `--full`; persists each not-already-present activity via `ActivityStore.save(external_id, raw_json)`.
   - `runalytics --source strava recommend|runs|pace` → `StravaJsonActivitySource.load()` reads stored JSON, maps to `Run`s (cadence normalized), feeds the unchanged query path.

4. **Technology choices & rationale**:
   - **stdlib `urllib`** for HTTP and **`json`** for parsing — zero new runtime dependencies, keeps the dependency surface minimal (consistent with the no-pandas/pure-Python ethos). A thin `StravaApiClient` confines all I/O.
   - **Raw JSON persistence** keyed by `<external_id>.json` under a store dir inside the (already gitignored) `data/` tree — faithful to source, trivially idempotent (dedup = file exists), and the single mapping point lives in one adapter.
   - **Manual auth-code paste** OAuth flow — no local redirect server, simplest for a single-user CLI; refresh token stored once, access token refreshed on demand and cached with expiry.

5. **Business logic & validation**:
   - **Runs only**: filter Strava `type`/`sport_type == Run`; non-runs are skipped before any streams call (saves quota).
   - **Cadence normalization**: Strava running cadence is per-leg; the mapper doubles it to full steps/min at the boundary.
   - **Idempotent incremental sync**: dedup by external id; `--full` backfills, default fetches only newer than the latest stored activity.
   - **Rate-limit & failure handling**: on HTTP 429 stop cleanly leaving already-saved activities intact (partial-safe, resumable); auth/refresh failures surface as domain errors.
   - **Error handling strategy**: adapters wrap `urllib`/`json`/OAuth failures as `RunalyticsError` subclasses; CLI catches `RunalyticsError`, renders Rich output, exits non-zero — identical to the existing command pattern (no global exception-handler construct; this is a CLI, not a web service).

## Structure

### Inheritance Relationships
1. `ActivitySource` interface (existing ABC) defines `load() -> list[Run]`.
2. `StravaJsonActivitySource` implements `ActivitySource` (reads the JSON store).
3. `RemoteActivitySource` interface (new ABC) defines `fetch_run_activities(since) -> list[RemoteActivity]`.
4. `StravaApiClient` implements `RemoteActivitySource` (HTTP + OAuth).
5. `ActivityStore` interface (new ABC) defines `save`, `existing_ids`, `latest_start_time`.
6. `JsonActivityStore` implements `ActivityStore` (filesystem JSON store).
7. New exceptions extend `RunalyticsError`: `StravaAuthError`, `StravaApiError`, `ActivityImportError`, `ConfigError`.

### Dependencies
1. `cli/auth` injects a `StravaAuth` helper + config writer; `cli/import` injects `App.import_service`.
2. `ImportService` depends on `RemoteActivitySource` and `ActivityStore` (both via constructor injection).
3. `StravaApiClient` depends on `StravaConfig` and a `StravaAuth` token provider.
4. `StravaJsonActivitySource` depends on the store directory and a pure `strava_mapper` module.
5. `RecommendationService` (unchanged) depends only on `ActivitySource`.
6. `bootstrap.create_app` builds either `FitActivitySource` or `StravaJsonActivitySource` (by `--source`), and the command-side `ImportService` (`StravaApiClient` + `JsonActivityStore`).
7. `parse_strava_datetime` (a module-level helper in `strava_api_client`) is the single Strava-timestamp parser, reused by `strava_mapper` and `json_activity_store` so the naive-UTC parsing rule lives in one place.

### Layered Architecture
1. CLI Layer (`cli/`): `auth`, `import` commands + existing query commands; argument parsing and Rich output only.
2. Service Layer (`services/`): `ImportService` (command) + `RecommendationService` (query) — orchestration over ports.
3. Domain Layer (`domain/`): models (`Run`, `TrackPoint`+`cadence`, `RemoteActivity`, `ImportResult`), ports (`ActivitySource`, `RemoteActivitySource`, `ActivityStore`), exceptions, pure `analysis`/`units`. No I/O.
4. Adapter Layer (`adapters/`): `StravaApiClient`, `JsonActivityStore`, `StravaJsonActivitySource`, pure `strava_mapper`, `StravaAuth`.
5. Config Layer (`config/`): `StravaConfig` dataclass + loader/writer for the home-dir config file.
6. Wiring (`bootstrap.py`): object-graph construction and source selection.

## Operations

### Update Domain Model - TrackPoint (`runalytics/domain/models.py`)
1. Responsibility: carry the new optional cadence dimension without breaking existing producers.
2. Attributes:
   - `cadence`: `int | None` — full steps per minute; appended as the last field, defaulting to keep construction backward-compatible.
3. Constraints: additive and optional only; `FitActivitySource` continues to construct `TrackPoint` (passing `cadence=None`). No other model field changes.

### Create Domain DTOs (`runalytics/domain/models.py`)
1. `RemoteActivity` (frozen dataclass): `external_id: str`, `start_time: datetime`, `raw_json: str` — the provider-agnostic carrier the command service moves from fetch to store without parsing provider shapes.
2. `ImportResult` (frozen dataclass): `fetched: int`, `imported: int`, `skipped: int` — command acknowledgement for CLI reporting.

### Create Domain Ports (`runalytics/domain/ports/`)
1. `remote_activity_source.py` — `RemoteActivitySource(ABC)`:
   - `fetch_run_activities(self, since: datetime | None) -> list[RemoteActivity]`: return run activities (optionally only those started after `since`), newest-or-oldest order irrelevant (service dedups).
2. `activity_store.py` — `ActivityStore(ABC)`:
   - `save(self, external_id: str, raw_json: str) -> None`
   - `existing_ids(self) -> set[str]`
   - `latest_start_time(self) -> datetime | None`

### Create New Exceptions (`runalytics/domain/exceptions.py`)
1. `StravaAuthError(RunalyticsError)` — OAuth/token failures.
2. `StravaApiError(RunalyticsError)` — non-auth HTTP/API failures (includes rate limit).
3. `ActivityImportError(RunalyticsError)` — import orchestration failures.
4. `ConfigError(RunalyticsError)` — missing/invalid credentials configuration.

### Create Config - StravaConfig (`runalytics/config/settings.py`)
1. Responsibility: hold Strava credentials and locate the home-dir config + token cache.
2. Attributes: `client_id: str`, `client_secret: str`, `refresh_token: str`.
3. Methods:
   - classmethod `load(config_dir: Path = DEFAULT_CONFIG_DIR) -> StravaConfig`: read `<config_dir>/strava.json`; raise `ConfigError` if absent/incomplete/malformed.
   - instance `save(config_dir: Path = DEFAULT_CONFIG_DIR) -> Path`: write the config file with `0o600` permissions, creating the directory; return the written path (used by the `auth` CLI to report the location).
   - module-level `token_cache_path(config_dir: Path = DEFAULT_CONFIG_DIR) -> Path` and `DEFAULT_CONFIG_DIR = ~/.config/runalytics` (override for tests).

### Implement Auth Helper - StravaAuth (`runalytics/adapters/strava_auth.py`)
1. Responsibility: turn credentials into a valid bearer access token; perform the one-time code exchange.
2. Core Methods:
   - `build_authorize_url(client_id, redirect_uri="http://localhost", scope="activity:read_all") -> str`: the URL the user opens.
   - `exchange_code(client_id, client_secret, code) -> str`: POST `oauth/token` (grant_type=authorization_code) → return refresh token; wrap failures as `StravaAuthError`.
   - `access_token() -> str`: POST `oauth/token` (grant_type=refresh_token) using `StravaConfig`; cache `(token, expires_at)` to a token-cache file; return cached token while unexpired. Wrap failures as `StravaAuthError`.
3. Dependency Injection: `StravaConfig` + token-cache `Path`. Uses stdlib `urllib`/`json` only.

### Implement Remote Adapter - StravaApiClient (`runalytics/adapters/strava_api_client.py`)
1. Interface: implements `RemoteActivitySource`.
2. Core Method `fetch_run_activities(since)`:
   - Input handling: convert `since` to an epoch `after` query param when provided.
   - Logic:
     - Page `GET /api/v3/athlete/activities` (per_page up to 200) with bearer token from `StravaAuth.access_token()`, following pages until empty.
     - Filter to running activities (`type`/`sport_type == "Run"`).
     - For each run, `GET /api/v3/activities/{id}/streams?keys=time,latlng,distance,altitude,velocity_smooth,heartrate,cadence,watts&key_by_type=true`.
     - Bundle the summary activity + streams into one JSON object; serialize to a string; build `RemoteActivity(external_id=str(id), start_time=<parsed UTC>, raw_json=...)`.
   - Exception Handling: HTTP 401 → `StravaAuthError`; 429 → `StravaApiError` flagged rate-limited (caller stops gracefully); other non-2xx / `urllib`/`json` errors → `StravaApiError`.
   - Return: `list[RemoteActivity]`.
3. Dependency Injection: `StravaAuth`, base URL (default `https://www.strava.com`). stdlib `urllib`/`json` only.

### Implement Store Adapter - JsonActivityStore (`runalytics/adapters/json_activity_store.py`)
1. Interface: implements `ActivityStore`.
2. Methods:
   - `save(external_id, raw_json)`: write `<store_dir>/<external_id>.json` (create dir; atomic write).
   - `existing_ids()`: set of stem names of `*.json` in the store dir.
   - `latest_start_time()`: parse stored activities' start times (via the shared `parse_strava_datetime`), return the max, or `None` when empty.
3. Dependency Injection: `store_dir: Path` (default `data/strava`).

### Implement Mapper - strava_mapper (`runalytics/adapters/strava_mapper.py`)
1. Responsibility: pure transform of one bundled Strava JSON object → `Run` (no I/O).
2. Method `to_run(raw_json: str) -> Run`:
   - Parse JSON; read summary fields (id, start_date UTC via the shared `parse_strava_datetime`, distance m, elapsed/moving time s, total calories).
   - Build `track`: zip the per-type streams by index → `TrackPoint`s; `timestamp = start_time + time_offset`; `latlng` → latitude/longitude (decimal degrees, no semicircle conversion); `velocity_smooth` → `speed_mps`; `cadence` → `cadence * 2` (steps/min); `watts` → `power`; `heartrate` → `heart_rate`; `altitude` → `altitude_m`; tolerate missing streams (set `None`).
   - Compute summary aggregates via the shared domain helper `summarize_track` (avg pace from distance/time, avg/max HR, avg power, elevation gain).
   - `source = f"strava:{id}"`; return fully-populated `Run`.

### Create Domain Helper - summarize_track (`runalytics/domain/analysis.py`)
1. Responsibility: pure aggregation reused by the Strava mapper (FIT adapter left unchanged — conservative).
2. Method `summarize_track(track: list[TrackPoint], distance_m: float, duration_s: float) -> TrackSummary`:
   - Returns avg pace (via `units.pace_from_distance_time`), avg/max heart rate, avg power, elevation gain (sum of positive altitude deltas) — each `None`/`0.0` when data absent.
   - `TrackSummary` is a small frozen dataclass in `domain/models.py`.

### Implement Read Adapter - StravaJsonActivitySource (`runalytics/adapters/strava_json_activity_source.py`)
1. Interface: implements `ActivitySource`.
2. Method `load()`:
   - Read every `*.json` in the store dir, `strava_mapper.to_run` each, return sorted oldest→newest (port contract).
   - Wrap parse failures as `ActivityLoadError`.
3. Dependency Injection: `store_dir: Path`.

### Implement Command Service - ImportService (`runalytics/services/import_service.py`)
1. Interface Definition: command service; depends on `RemoteActivitySource` + `ActivityStore`.
2. Core Method `import_new(full: bool = False) -> ImportResult`:
   - Input Validation: none beyond the flag.
   - Business Logic: `since = None if full else store.latest_start_time()`; `fetched = remote.fetch_run_activities(since)`; `existing = store.existing_ids()`; for each fetched whose `external_id` not in `existing` → `store.save(...)`, count imported; others counted skipped.
   - Exception Handling: propagate `StravaAuthError`/`StravaApiError` (incl. rate limit) to the CLI; wrap store-write failures as `ActivityImportError`. Fetch is atomic (all-or-raises); because writes are per-file and sync is incremental, an interrupted import leaves prior activities intact and a re-run resumes from `latest_start_time()`.
   - Return: `ImportResult(fetched, imported, skipped)`.
3. Dependency Injection: constructor args `remote_activity_source`, `activity_store`.

### Create CLI Command - auth (`runalytics/cli/auth.py`)
1. Responsibility: one-time OAuth onboarding.
2. Logic:
   - With no code: print `StravaAuth.build_authorize_url(...)` and instruct the user to approve and copy the `code` param.
   - With `--code` (or prompt): `exchange_code(...)` → `StravaConfig.save(...)`; print success.
   - Requires `--client-id`/`--client-secret` (or read from env) on first run; persisted thereafter.
   - Catch `RunalyticsError` → Rich error, exit non-zero.

### Create CLI Command - import (`runalytics/cli/import_cmd.py`)
1. Responsibility: trigger a sync.
2. Options: `--full` (backfill all; default incremental).
3. Logic: call `ctx.obj.import_service.import_new(full)`; render `ImportResult` (e.g. "Imported N new runs, skipped M") via Rich; catch `RunalyticsError` → exit non-zero.

### Update Wiring - bootstrap & main (`runalytics/bootstrap.py`, `runalytics/cli/main.py`)
1. `App` gains `import_service: ImportService | None = None` (defaults to None so query-only constructors/tests need not pass it; set when credentials are present).
2. `create_app(data_dir, source="fit", config_dir=DEFAULT_CONFIG_DIR)`:
   - Read source: `source == "strava"` → `StravaJsonActivitySource(data_dir/"strava")`; else `FitActivitySource(data_dir)`.
   - Command side: delegate to a private `_create_import_service(store_dir, config_dir)` helper that returns an `ImportService` when `StravaConfig.load` succeeds (build `StravaAuth` → `StravaApiClient` + `JsonActivityStore`), else `None`.
3. `main.cli` gains a global `--source [fit|strava]` option (default `fit`); registers `auth` and `import` commands; `import` errors clearly if `import_service is None` (run `auth` first).

## Norms
1. **Type hints**: full annotations on every function/method; mypy strict must pass. No `Any` — narrow untyped JSON via `isinstance` (mirror `_as_float` in `fit_activity_source.py`); model JSON payloads as `str` in transit and parse inside adapters.
2. **Unions & types**: `|` unions (no `Optional`/`Union`); `Path` not `str` for filesystem locations; `datetime` in UTC, naive — consistent with the existing FIT path (`fitparse` yields naive UTC) so ordering/dating matches.
3. **Dependency injection**: adapters and services take collaborators via constructor args; no global state. `bootstrap` is the only wiring site.
4. **Ports**: ABCs with `@abstractmethod`; one interface per file under `domain/ports/`.
5. **Exception handling**: all new exceptions inherit `RunalyticsError`; adapters wrap library errors (`urllib.error.URLError`, `json.JSONDecodeError`, OAuth failures) as domain exceptions; CLI catches `RunalyticsError`, renders Rich output, exits non-zero. No Result types — try/except.
6. **Secrets**: never log or print tokens/secrets; config file written `0o600` under `~/.config/runalytics`; the local store lives under the already-gitignored `data/`. Add `.config`-style paths are outside the repo by design.
7. **Dependencies**: no new runtime dependency — stdlib `urllib`/`json` only; `requests`/`httpx` explicitly avoided.
8. **Testing (TDD, co-located `test_<module>.py`)**:
   - Domain/service tests stay pure: `ImportService` tests mock `RemoteActivitySource` + `ActivityStore` (`MagicMock(spec=...)`); `FakeActivitySource` continues to serve higher layers.
   - Adapter tests use **recorded JSON fixtures** (committed sample Strava activity + streams payloads), never the live network; `strava_mapper` tested as a pure function; `JsonActivityStore` tested against `tmp_path`.
   - Test names: `test_<what>_<condition>_<expected>`.
9. **Formatting/lint**: ruff check + format clean; line length 99.
10. **Documentation**: module docstrings explain the adapter's external contract (endpoints, units, quirks like per-leg cadence), matching the style of `fit_activity_source.py`.

## Safeguards
1. **Functional Constraints**: only `type/sport_type == "Run"` activities are imported; non-runs filtered before fetching streams. `import` with no configured credentials fails with a clear "run `auth` first" message and non-zero exit.
2. **Performance Constraints**: incremental sync fetches only activities newer than `latest_start_time()`; streams fetched once per new activity then cached locally; subsequent analysis does zero network I/O.
3. **Security Constraints**: client secret and refresh token never committed, never logged; config file permissions `0o600`; tokens transmitted only over HTTPS to `www.strava.com`; scope limited to `activity:read_all`.
4. **Integration Constraints**: HTTP via stdlib `urllib` only; handle pagination of `/athlete/activities` fully (no first-page-only import); on HTTP 429 raise `StravaApiError` and abort the run — already-stored activities remain intact and an incremental re-run resumes from `latest_start_time()`.
5. **Business Rule Constraints**: idempotent — re-import never duplicates (dedup by `external_id` filename); cadence normalized to full steps/min (×2) at the adapter boundary; `latlng` treated as decimal degrees (no semicircle conversion); timestamps normalized to naive UTC.
6. **Exception Handling Constraints**: every failure path raises a `RunalyticsError` subclass with a clear, non-sensitive message (no token/secret leakage); all are caught at the CLI boundary; partial imports never corrupt the store (atomic per-file writes).
7. **Technical Constraints**: `domain/` and `services/` import no `urllib`/`json`/OAuth/HTTP symbols (dependency rule enforced); the only `domain` change is the additive optional `TrackPoint.cadence` and the pure `summarize_track`/`TrackSummary` helper; `FitActivitySource` and all existing tests remain unchanged and green; mypy strict and ruff stay clean.
8. **Data Constraints**: activities lacking streams map to a valid `Run` with `None`/empty track (consistent with existing sparse-data handling); missing individual stream channels yield `None` fields; `ActivitySource.load()` always returns runs sorted oldest→newest.
9. **API/Interface Constraints**: `ActivitySource` contract unchanged; new ports (`RemoteActivitySource`, `ActivityStore`) are minimal and provider-agnostic (`RemoteActivity.raw_json` carries the payload as an opaque string so the command service never parses provider shapes); CLI surface adds only `auth`, `import`, and a global `--source` option.
