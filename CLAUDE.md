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
  `RecommendationService` is the **query side** (CQS): `list_runs()`, `recommend()`.
- `cli/` — thin Click commands; `main.py` calls `bootstrap.create_app()` and stores
  the `App` on the Click context. All Rich output lives here; services return domain
  objects, never formatted strings.
- `bootstrap.py` — single place that builds the object graph (adapters → services).

CQS note: everything today is read-only (queries). When write operations appear
(e.g. a training log, persisted plans), keep command and query methods separate.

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
