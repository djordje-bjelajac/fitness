# Type-Aware Activity Import (Multi-Sport Expansion — Stage 1)

## Requirements

Implement type-aware activity import so the local Strava archive faithfully stores **all** of the
athlete's recorded activity types (not only runs), while keeping every existing run analytic
provably unchanged. Introduce a provider-agnostic `ActivityType` concept as the shared vocabulary
for the whole fitness-centre roadmap, and open the run-only outbound fetch into an all-types fetch.
Deliver TDD-first, honouring the hexagonal dependency rule (domain never learns Strava's strings),
mypy strict, and ruff clean. Aggregate generalisation (`Run → Activity`) is explicitly out of scope
— deferred to Stage 2.

Boundaries: **command/write side broadens; query/read side stays run-only.** No store schema change
(raw JSON already carries `sport_type`). No new third-party dependency. No changes to
`RecommendationService`, `RunRecommendations`, `PaceBands`, `PacePlan`, or CLI read commands
(`runs`, `recommend`, `pace`).

## Entities

```mermaid
classDiagram
direction TB

class ActivityType {
    <<enumeration>>
    RUN
    STRENGTH
    FUNCTIONAL
    MOBILITY
    OTHER
}

class Run {
    +RunId id
    +str source
    +datetime start_time
    +float distance_km
    +float|None avg_pace_min_km
    note "UNCHANGED — Stage 1 does not touch the read aggregate"
}

class RemoteActivity {
    +str external_id
    +datetime start_time
    +str raw_json
    note "UNCHANGED — opaque provider payload"
}

class RemoteActivitySource {
    <<abstract port>>
    +fetch_activities(since) list~RemoteActivity~
}

class strava_activity_type {
    <<module · pure functions>>
    +classify(sport_type, type) ActivityType
    +is_cardio(ActivityType) bool
    -_STRAVA_TO_ACTIVITY_TYPE dict
    -_CARDIO_TYPES frozenset
}

class StravaApiClient {
    <<adapter>>
    +fetch_activities(since) list~RemoteActivity~
    -_fetch_one(token, summary) RemoteActivity
}

class ActivitySource {
    <<abstract port>>
    +load() list~Run~
}

class StravaJsonActivitySource {
    <<adapter · read>>
    +load() list~Run~
    -_activity_type(raw_json) ActivityType
}

StravaApiClient ..|> RemoteActivitySource : implements
StravaJsonActivitySource ..|> ActivitySource : implements
strava_activity_type --> ActivityType : produces
StravaApiClient --> strava_activity_type : classifies each summary
StravaApiClient --> RemoteActivity : bundles all types
StravaJsonActivitySource --> strava_activity_type : classifies each payload
StravaJsonActivitySource --> Run : produces (RUN only)
```

**Conservative note:** the only *new* domain entity is the `ActivityType` enum. `Run`, `RunId`,
`RemoteActivity`, `ImportResult`, and both ports' *contracts* keep their existing shape (one method
rename on `RemoteActivitySource`). No DTO wrappers, no store-record type, no metric entities — those
belong to later stages.

**As-built note:** the classifier is a **pure-function module** (`strava_activity_type.py`),
not a class — free functions plus a module-level `_STRAVA_TO_ACTIVITY_TYPE` map and `_CARDIO_TYPES`
frozenset. This is the lighter, more idiomatic shape for stateless mapping in this codebase.

## Approach

1. **Domain vocabulary (pure):**
   - Add `ActivityType` as a domain `Enum` with a minimal, roadmap-aligned set: `RUN`, `STRENGTH`,
     `FUNCTIONAL` (HYROX/HIIT/CrossFit), `MOBILITY` (yoga/stretching), and `OTHER` as the mandatory
     catch-all. Domain stays free of any Strava string literal.

2. **Provider mapping (adapter):**
   - A pure Strava classifier translates Strava's `sport_type` (preferred) / `type` (fallback) into
     `ActivityType`, mirroring the both-fields check already in `_is_run`. Unknown/absent → `OTHER`
     (never raises). A companion `is_cardio` predicate marks types whose per-second streams are worth
     fetching (RUN today; extensible later).
   - This is the *only* place Strava vocabulary lives — honouring domain ← adapters dependency.

3. **Outbound fetch broadening (command side):**
   - Rename the outbound port method from run-specific to all-types semantics and delete the
     `_is_run` gate in `StravaApiClient`. Classify each activity summary; **skip the per-activity
     streams call for non-cardio types** (429 mitigation — strength/mobility carry no meaningful
     stream), still bundling them into `RemoteActivity`. Existing 401/429/error wrapping is retained.

4. **Read-side narrowing (query side):**
   - `StravaJsonActivitySource.load()` classifies each stored payload and **retains only `RUN`**
     before mapping to `Run`. This is the linchpin that keeps run analytics byte-for-byte unchanged
     once the store is mixed. Non-run payloads are silently skipped (never mapped, never crash).

5. **Service/CLI:**
   - `ImportService` calls the renamed port method; behaviour (idempotent, incremental by
     `latest_start_time`, id-keyed) is otherwise identical. CLI `import` output/semantics unchanged
     for the user (it simply now archives all types). The existing `cli/main` `RunalyticsError`
     boundary remains the single error-handling surface — no new global handler.

6. **Backfill reality:** because the store is currently run-only, non-run history is fetched only by
   an explicit `import --full`. Incremental import will pick up *new* non-run activities going
   forward. This is documented, not automated, in Stage 1.

## Structure

### Inheritance Relationships
1. `ActivityType` extends `enum.Enum` (domain, pure — no I/O, no third-party imports).
2. `StravaApiClient` implements the `RemoteActivitySource` port (method renamed to `fetch_activities`).
3. `StravaJsonActivitySource` implements the `ActivitySource` port (`load() -> list[Run]`, now type-filtered).
4. Exceptions in play remain subclasses of `RunalyticsError`: `StravaApiError`, `StravaAuthError`
   (fetch path), `ActivityLoadError` (read path), `ActivityImportError` (store path). No new exception type required.

### Dependencies
1. `ImportService` depends on `RemoteActivitySource` + `ActivityStore` ports (unchanged wiring; renamed call).
2. `StravaApiClient` depends on `StravaAuth` (existing) and the new `strava_activity_type` pure-function module (`classify`/`is_cardio`); `_is_run` was **deleted**, its role replaced by per-item `classify`.
3. `StravaJsonActivitySource` depends on `strava_mapper` (existing) and the `strava_activity_type` module (via its private `_activity_type` header parse).
4. `bootstrap.create_app` wiring is unchanged (same concrete adapters behind the same ports).

### Layered Architecture
1. Domain Layer: adds `ActivityType`; ports keep pure ABC contracts; `Run`/`RemoteActivity` untouched. Zero third-party imports.
2. Adapters Layer: `strava_activity_type` (new, pure-function module), `StravaApiClient` (broadened fetch + streams-skip), `StravaJsonActivitySource` (read filter), `strava_mapper` (unchanged).
3. Services Layer: `ImportService` (call-site rename only); `RecommendationService` untouched.
4. CLI Layer: `import` command behaviour broadens transparently; read commands untouched.
5. Error-Handling Boundary: existing `cli/main` catch of `RunalyticsError` → Rich output, non-zero exit. No change.

## Operations

> Execution order respects TDD (failing test precedes implementation) and dependency order:
> domain → classifier → port/adapter fetch → read filter → service → full verification.

### O1 · Create Domain Enum — `ActivityType`
1. Responsibility: provider-agnostic classification vocabulary for training sessions.
2. Location (as built): `runalytics/domain/models.py`, directly after the `Effort` enum. Import path
   `from runalytics.domain.models import ActivityType`. (The alternative standalone module was not
   needed.)
3. Members: `RUN`, `STRENGTH`, `FUNCTIONAL`, `MOBILITY`, `OTHER` (string-valued, lowercase, matching
   the `Effort` enum style).
4. Constraints: pure `enum.Enum`; no I/O; no Strava strings; full type hints.

### O2 · (TDD) Create Adapter Classifier — `strava_activity_type` module
1. Test first — `runalytics/adapters/test_strava_activity_type.py` (14 cases):
   - `test_classify_sport_type_run_returns_run`
   - `test_classify_trail_and_virtual_run_return_run`
   - `test_classify_weight_training_returns_strength`
   - `test_classify_hiit_and_crossfit_return_functional` (asserts Crossfit, HIIT, and Workout)
   - `test_classify_yoga_returns_mobility`
   - `test_classify_pilates_returns_mobility`
   - `test_classify_physical_therapy_returns_strength`
   - `test_classify_unknown_type_returns_other`
   - `test_classify_prefers_sport_type_over_type`
   - `test_classify_unmapped_sport_type_ignores_type` (present-but-unmapped `sport_type` → OTHER)
   - `test_classify_falls_back_to_type_when_sport_type_absent`
   - `test_classify_missing_both_returns_other`
   - `test_classify_non_string_input_returns_other` (untyped-JSON guard)
   - `test_is_cardio_true_only_for_run` (Stage-1 scope)
2. Implement `runalytics/adapters/strava_activity_type.py` — a **pure-function module** (not a class):
   - Module-level `_STRAVA_TO_ACTIVITY_TYPE: dict[str, ActivityType]` mapping
     `Run/TrailRun/VirtualRun → RUN`; `WeightTraining/PhysicalTherapy → STRENGTH`;
     `Workout/Crossfit/HighIntensityIntervalTraining → FUNCTIONAL`; `Yoga/Pilates → MOBILITY`.
   - Module-level `_CARDIO_TYPES: frozenset[ActivityType]` = `{RUN}`.
   - `classify(sport_type: object, type: object) -> ActivityType`: **`sport_type` is authoritative
     when it is a string** — map it, or return `OTHER` (do NOT fall through to `type`). Only when
     `sport_type` is not a string is `type` consulted (map it, or `OTHER`). This prevents an unmapped
     granular `sport_type` (e.g. `Pilates`/`PhysicalTherapy`, whose coarse `type` is `Workout`) from
     being mis-coarsened. Total — never raises.
   - `is_cardio(activity_type: ActivityType) -> bool`: membership in `_CARDIO_TYPES`.
3. Constraints: pure functions, no I/O, `object`+`isinstance` narrowing (mirror `_as_float`), no `Any`.

### O3 · Rename Outbound Port Method — `RemoteActivitySource`
1. `runalytics/domain/ports/remote_activity_source.py`: rename `fetch_run_activities` →
   `fetch_activities(self, since: datetime | None) -> list[RemoteActivity]`; update docstring to
   "Return activities of all types, optionally only those started after `since`."
2. Update the single call site in `runalytics/services/import_service.py` (`self._remote.fetch_activities(since)`).
3. Constraint: keep the signature otherwise identical; no behavioural change at the port contract level.

### O4 · (TDD) Broaden `StravaApiClient.fetch_activities` + streams-skip
1. Test first — extend `runalytics/adapters/test_strava_api_client.py` (stub `_get`/`urlopen`, never network):
   - `test_fetch_activities_returns_all_types_not_only_runs` (mixed-type page → all bundled)
   - `test_fetch_activities_skips_streams_for_non_cardio` (assert streams endpoint not called for STRENGTH/MOBILITY)
   - `test_fetch_activities_fetches_streams_for_runs` (RUN still bundles streams)
   - `test_fetch_activities_classifies_per_item_within_mixed_page`
   - `test_fetch_activities_respects_since_pagination` (regression of existing paging)
2. Implement (as built): `_is_run` **deleted**. The page loop now keeps every `dict` summary; the
   per-item classification and streams-skip moved **into `_fetch_one`**, which calls
   `classify(summary["sport_type"], summary["type"])` and fetches streams only when `is_cardio(...)`.
   Non-cardio activities bundle `streams = {}` (empty dict). Every activity still yields a
   `RemoteActivity`. 401→`StravaAuthError`, 429→`StravaApiError`, and generic error wrapping unchanged.
   The module docstring was updated ("activities of all types … streams only for cardio types").
3. Constraint: no new HTTP calls introduced for non-cardio; existing cardio path unchanged.

### O5 · (TDD) Read-Side Filter — `StravaJsonActivitySource.load`
1. Test first — new `runalytics/adapters/test_strava_json_activity_source.py` (inline JSON fixtures in
   tmp dir; 5 cases as built):
   - `test_load_returns_only_run_activities_from_mixed_store`
   - `test_load_ignores_strength_payload_without_error`
   - `test_load_preserves_start_time_ordering_with_mixed_types`
   - `test_load_run_only_store_unchanged` (existing behaviour regression)
   - `test_load_missing_directory_returns_empty`
2. Implement (as built): add a private static helper `_activity_type(raw_json: str) -> ActivityType`
   that `json.loads` the bundle, reads `bundle["activity"]`, and returns
   `classify(activity["sport_type"], activity["type"])` (or `OTHER` if the activity object is
   missing/malformed). In `load()`, read each `*.json` once; skip unless `_activity_type(...)` is
   `ActivityType.RUN`; otherwise `strava_mapper.to_run(raw)` and append. Preserve existing
   `sorted(... key=start_time)` and `ActivityLoadError` wrapping of `OSError`/`ValueError`
   (`json.loads` errors surface as `ValueError`, caught by the same guard).
3. Constraint: run-only stores must yield the identical `list[Run]` as before (no reordering, no drops).

### O6 · Update `ImportService` Wiring & Test
1. `runalytics/services/import_service.py`: call `fetch_activities` (from O3). No other logic change.
2. Test — `runalytics/services/test_import_service.py` (mock the port, per convention):
   - `test_import_persists_all_fetched_activity_types`
   - `test_import_still_idempotent_skips_existing_ids`
   - `test_import_incremental_uses_latest_start_time`
3. Constraint: command/query separation intact; mock the `RemoteActivitySource`/`ActivityStore` ports, not concrete adapters.

### O7 · Full Verification Gate — DONE
1. Full suite: `.venv/bin/python -m pytest` → **74 passed** (was 68; +11 classifier, +5 read-source
   filter, existing api-client/import-service tests updated to the new contract). Run-analytics tests
   (RecommendationService, analysis, FitActivitySource) untouched and green.
2. `.venv/bin/mypy runalytics/` (strict) → no issues, 48 files; `ruff check` + `ruff format --check` → clean.
3. Documentation: `CLAUDE.md` Strava-import section updated — added a "Multi-sport archive (Stage 1)"
   paragraph covering all-types fetch, `ActivityType`, adapter-side classification, cardio-only
   streams, read-side RUN filter, and the `--full` backfill note.

## Norms

1. **Type hints & typing:** full hints everywhere; mypy strict; **no `Any`** — use `object` +
   `isinstance` narrowing for untyped `fitparse`/JSON (mirror `_as_float`/`_as_int`). `|` unions, not
   `Optional`/`Union`. `Path` not `str`.
2. **Enums & dataclasses:** `ActivityType` follows the `Effort` enum style (string values,
   lowercase). Models stay anemic frozen dataclasses; logic lives in analysis/adapters, not models.
3. **Ports & adapters:** ports are ABCs with `@abstractmethod`; adapters take dependencies via
   constructor injection; provider vocabulary (Strava strings) lives only in adapters.
4. **Exception handling:** adapters wrap library errors as `RunalyticsError` subclasses
   (`urllib`/`json` → `StravaApiError`; read failures → `ActivityLoadError`). No Result types —
   try/except. The classifier **never raises** (unknown → `OTHER`). CLI remains the sole rendering
   boundary; no new global handler.
5. **Testing (TDD):** write failing `test_<module>.py` co-located with the code *before*
   implementation. Names: `test_<what>_<condition>_<expected>`. Service tests mock ports
   (`MagicMock(spec=...)`); adapter tests use inline JSON fixtures / stubbed `urlopen` — **never the
   network**; `FitActivitySource` tests run against committed data, skipping cleanly if absent.
6. **Dependencies:** stdlib only (`urllib`, `json`, `enum`) — **no new third-party dependency**, no
   pandas/numpy. Domain imports nothing from services/adapters/cli.
7. **Formatting/lint:** ruff (line-length 99, py312, rules E/F/I/UP) clean; conventional-commit
   messages (`feat:` for the enum/fetch, `test:` acceptable where isolated, `docs:` for CLAUDE.md).

## Safeguards

1. **Functional constraints:** `runs`, `recommend`, `pace` output MUST be byte-for-byte unchanged —
   verified by the existing analytics tests passing untouched plus O5's run-only regression test.
   The read side MUST filter to `RUN`; a mixed store must never map a non-run payload as a `Run`.
2. **Performance constraints:** non-cardio activities MUST NOT trigger the per-activity streams call
   (bounded API growth); the existing 429→`StravaApiError` handling is retained; a `--full` backfill
   is treated as explicit and resumable (id-keyed, incremental restart from latest stored).
3. **Security constraints:** no secret is logged or persisted; no change to `StravaConfig`/token
   handling; `0o600` config perms unaffected; no new outbound endpoints.
4. **Integration constraints:** the port method rename is internal — ALL call sites (ImportService)
   MUST be updated in the same change; `bootstrap` wiring unchanged; no store schema change (raw JSON
   already carries `sport_type`).
5. **Business-rule constraints:** every activity is classifiable — unknown/missing Strava type MUST
   resolve to `ActivityType.OTHER`. `sport_type` is authoritative when present (map it, else `OTHER`);
   `type` is consulted ONLY when `sport_type` is absent — an unmapped-but-present `sport_type` MUST
   NOT be coarsened via `type`. The mapping is per-item within a mixed page.
6. **Exception-handling constraints:** adapter/library failures surface as `RunalyticsError`
   subclasses with clear messages exposing no sensitive internals; the CLI boundary renders them and
   exits non-zero; the classifier is total (never throws).
7. **Technical constraints:** Python 3.12, hexagonal dependency rule (domain ← services ←
   adapters/cli, never inward), pure domain, stdlib-only, mypy strict, ruff clean.
8. **Data constraints:** stored raw payloads MUST retain `sport_type`/`type` (verified — present in
   all 338 current files); ordering by `start_time` preserved; `RunId` continues to generate on
   construction. **Empirical note:** the current store is 100% `Run`, so the STRENGTH/FUNCTIONAL/
   MOBILITY mappings are based on Strava's documented `sport_type` vocabulary and become verifiable
   only after a post-Stage-1 `import --full` backfill.
9. **API/contract constraints:** outbound port exposes `fetch_activities(since)` returning
   `list[RemoteActivity]` of all types; inbound `ActivitySource.load()` contract unchanged
   (`list[Run]`); Strava endpoints/params unchanged except the conditional streams skip.

### Acceptance Criteria Coverage
| AC# | Description | Covered by |
|-----|-------------|------------|
| 1 | Import persists all activity types | O3, O4, O6 |
| 2 | Type recoverable via `ActivityType` | O1, O2 |
| 3 | Run analytics output unchanged | O5, O7 (regression) |
| 4 | Import idempotent & incremental | O6 |
| 5 | Domain purity (no Strava strings in domain, no new deps) | O1, O2, Norms 3/6 |
| 6 | Delivered TDD-first, mypy/ruff clean | O2/O4/O5/O6 (tests-first), O7 |
| 7 | HYROX/functional classified | O2 mapping — **empirically confirmed** by a 510-activity `--full` backfill: HYROX/functional logged as `HighIntensityIntervalTraining`(11)+`Workout`(1) → FUNCTIONAL; `WeightTraining`(68)+`PhysicalTherapy`(5) → STRENGTH; `Yoga`(52)+`Pilates`(6) → MOBILITY |
