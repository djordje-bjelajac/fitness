# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project goal

A data-driven approach to running. Ingest the user's tracked activities and turn
them into actionable guidance: **recommended distances and paces for future runs**.
First iteration scope: **runs only**. Recommendations are derived from the athlete's
*own* history, not generic training tables.

This project follows the same architecture as the sibling `../musikbox` project —
hexagonal architecture, DDD, CQS, TDD. Keep the two consistent; when a convention is
unclear here, check musikbox.

## Tech stack

- Python 3.12+, Click (CLI), Rich (terminal output)
- `fitparse` for decoding FIT files
- pytest (testing), mypy strict (type checking), ruff (lint + format)
- No pandas/numpy — analysis is pure Python so the domain stays dependency-free.

## Commands

```bash
.venv/bin/pip install -e ".[dev]"     # setup (editable + dev tools)
.venv/bin/runalytics runs             # run log table
.venv/bin/runalytics recommend        # distance/pace recommendations
.venv/bin/runalytics --data DIR runs  # alternate data directory
.venv/bin/runalytics auth --client-id ID --client-secret SECRET  # one-time Strava OAuth
.venv/bin/runalytics import [--full]                  # pull runs from Strava → data/strava/
.venv/bin/runalytics --source strava recommend        # analyze imported Strava runs
.venv/bin/python -m pytest            # all tests
.venv/bin/python -m pytest runalytics/domain/test_analysis.py::test_pace_bands_robust_to_one_slow_walking_run
.venv/bin/mypy runalytics/            # type check (strict)
.venv/bin/ruff check runalytics/      # lint
.venv/bin/ruff format runalytics/     # format
```

## Architecture

Hexagonal — a pure domain core with ports and adapters. **Dependency rule:
domain ← services ← adapters/cli. Never inward.**

- `domain/` — models, ports (ABCs), exceptions, and **pure analysis**.
  Zero imports from services/adapters/cli; no I/O; no third-party libraries.
  - `models.py` — anemic dataclasses (`Run`, `TrackPoint`, `RunId`, `PaceBands`,
    `RunRecommendations`). Logic lives in analysis/services, not on the models.
  - `units.py` — running-domain unit math (m/s → min/km). **Display formatting
    does NOT live here** — that's presentation (`cli/format.py`).
  - `analysis.py` — the recommendation engine as pure functions over `Run`s
    (pace bands, weekly volume, pace trend). This is where training logic belongs.
  - `ports/activity_source.py` — `ActivitySource` ABC: `load() -> list[Run]`.
  - `exceptions.py` — all exceptions inherit `RunalyticsError`.
- `adapters/` — implementations of ports, dependencies via constructor injection.
  - `fit_activity_source.py` — `FitActivitySource(data_dir)`, decodes `*_run.fit`.
  - `fake_activity_source.py` — `FakeActivitySource(runs)` for tests/dev.
- `services/` — orchestration; depends only on domain ports, never concrete adapters.
  - `RecommendationService` — **query side** (CQS): `list_runs()`, `recommend()`, `pace_plan()`.
  - `ImportService` — **command side**: `import_new()` fetches from Strava and persists
    locally. Mirrors musikbox's download→store→analyze split.
- `config/` — `StravaConfig` (client id/secret + refresh token) loaded from / saved to
  `~/.config/runalytics/` with `0o600` perms. **Secrets never committed, never logged.**
- `cli/` — thin Click commands; `main.py` calls `bootstrap.create_app()` and stores
  the `App` on the Click context. All Rich output lives here; services return domain
  objects, never formatted strings.
- `bootstrap.py` — builds the object graph; a global `--source fit|strava` selects the
  read adapter, and `ImportService` is wired only when Strava credentials are configured.

### Strava import (CQS command side)

The Strava integration is **adapters only** behind existing ports — domain and query
services are untouched bar one additive field (`TrackPoint.cadence`). `import` writes
raw activity JSON to `data/strava/<id>.json` (faithful, idempotent by id); `--source
strava` reads them back via `StravaJsonActivitySource`. All HTTP/OAuth/JSON-shape
knowledge stays in `adapters/strava_*` (stdlib `urllib`, no new deps). Strava reports
running cadence **per-leg** — the mapper doubles it to full steps/min. Adapter tests use
inline JSON fixtures / stubbed `urlopen`, never the network.

**Multi-sport archive (Stage 1).** `import` fetches activities of **all** types (not just
runs) so the store is a faithful multi-sport archive; the run analytics read side stays
run-only by filtering. The domain owns a provider-agnostic `ActivityType`
(RUN/STRENGTH/FUNCTIONAL/MOBILITY/OTHER); the Strava-string→type mapping lives in
`adapters/strava_activity_type.py` (`classify` is total — unknown → OTHER — and prefers
`sport_type` over `type`). The API client fetches per-second **streams only for cardio
types** (`is_cardio`, runs today) to bound API calls / 429 risk; non-cardio activities are
still stored, just stream-less. `StravaJsonActivitySource.load()` classifies each stored
payload and maps **only RUN** to `Run`, so `runs`/`recommend`/`pace` are unchanged. Note:
the store predates this change (run-only), so non-run history arrives only via an explicit
`import --full` backfill; incremental import picks up new non-runs going forward.

CQS note: `import` is the only write/command. Keep command and query methods separate.

## Data

`data/` holds Strava-exported FIT runs, named `YYYY_MM_DD_HHMM_run.fit` (the `_run`
suffix is the activity-type discriminator). FIT is Garmin's binary format — decode
with `fitparse`, never read directly. A file has one `session` (totals) and a stream
of per-second `record` messages. Strava's iOS export populates speed/distance/power/
GPS/altitude densely but **heart rate only sparsely (~20% of records)**, so HR
aggregates are computed defensively and may be `None`. SI units throughout (m, m/s,
s); coordinates are semicircles (converted to degrees in the FIT adapter).

### Recommendation logic (why it's shaped this way)

Pace bands are anchored on the **median moving pace**, not raw high percentiles — a
single slow/hilly run's long tail of stops and walking would otherwise push the
"easy" zone out to walking pace. Volume and long-run targets use the ~10% progression
rule off recent load. Keep new metrics grounded in the athlete's own data.

All recommendation metrics (bands, volume, trend, long-run target) are computed over a
**recency window** — `analysis.recent_runs(runs, window_weeks)`, default
`DEFAULT_WINDOW_WEEKS = 8`, anchored on the latest run (not wall-clock now) for
determinism. This matters with deep histories: a 7-year archive would otherwise dilute
weekly volume and flatten the trend. `recommend`/`pace` take `--weeks N` (`0` = all-time);
`RunRecommendations` reports both `run_count` (total) and `windowed_run_count`.

## Code style

- Full type hints everywhere; mypy strict. No `Any` — use `object` + `isinstance`
  narrowing (see `_as_float` in the FIT adapter for handling untyped `fitparse`).
- `|` unions (not `Optional`/`Union`); `Path` not `str`; f-strings; dataclasses not dicts.
- Ports are ABCs with `@abstractmethod`. Adapters take dependencies via DI.
- Error handling: adapters wrap library errors as domain exceptions
  (`fitparse` failure → `ActivityLoadError`); CLI catches `RunalyticsError` and renders
  Rich output, exits non-zero. No Result types — try/except.

## Testing

**TDD — write tests first.** Co-located `test_<module>.py` next to the code.

- pytest, plain functions (no `unittest.TestCase`); discovery via `testpaths`.
- Service tests **mock the ports** (`MagicMock(spec=ActivitySource)`), not adapters.
- Adapter tests use the **real** implementation: `FitActivitySource` runs against the
  committed `data/*.fit` files, skipping cleanly if absent.
- `FakeActivitySource` is the port double for higher layers.
- Test names: `test_<what>_<condition>_<expected>`.

## Commit style

Conventional commits: `feat:`, `fix:`, `test:`, `refactor:`, `docs:`, `chore:`.
