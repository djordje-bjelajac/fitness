# Runalytics

A data-driven approach to running. Decodes your Strava-exported `.fit` runs and
turns them into recommended **distances and paces** for future runs — grounded in
your own history, not generic training tables.

Built with hexagonal architecture, DDD, CQS, and TDD (consistent with `../musikbox`).

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

## Usage

Drop `*_run.fit` files (Strava → export) into `data/`, then:

```bash
.venv/bin/runalytics runs              # run log
.venv/bin/runalytics recommend         # distance + pace recommendations
.venv/bin/runalytics --data DIR runs   # use another data directory
```

## Development

```bash
.venv/bin/python -m pytest    # tests (co-located test_*.py)
.venv/bin/mypy runalytics/    # strict type check
.venv/bin/ruff check runalytics/ && .venv/bin/ruff format runalytics/
```

## How recommendations work

- **Pace bands** are anchored on your median moving pace (robust to stops and uphill
  walking); easy and tempo are bounded offsets from it.
- **Weekly volume** and **long-run** targets follow the ~10% progression rule off your
  recent load and longest run.
- **Pace trend** is a linear fit of average pace over time (needs ≥3 runs).

Conservative on a short history; sharpens as you log more runs. Heart rate is recorded
only sparsely in Strava's FIT export, so HR stats are best-effort.

## Layout

```
runalytics/
  domain/        models, ports, exceptions, pure analysis (no I/O, no deps)
    units.py     m/s → min/km
    analysis.py  pace bands, volume, trend → recommendations
    ports/       ActivitySource (ABC)
  adapters/      FitActivitySource (fitparse), FakeActivitySource (tests)
  services/      RecommendationService (CQS query side)
  cli/           Click commands + Rich output
  bootstrap.py   object-graph wiring
data/            *_run.fit source activities
```

See [CLAUDE.md](CLAUDE.md) for the architecture rules in detail.
