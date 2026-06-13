# Technical Specification: Per-Kilometer Pace Recommendation

## 1. Overview

**Purpose.** Add a CLI command that, given a target distance, recommends a
per-kilometer pace plan for the next run, computed from the athlete's own history
in `./data`.

**Command.** `runalytics pace <km> [--effort easy|steady|tempo] [--split PCT]`
- `<km>`: positive float, fractional allowed (e.g. `10`, `7.5`). km assumed.
- `--effort`: default `easy`. Maps to the existing `PaceBands` (easy/steady/tempo).
  No `race` level (no race band exists; out of scope).
- `--split`: negative-split spread as a percentage, default `2.0`; `0` = even pace.

**Success criteria.**
- Output is a per-km table: km index, target pace, cumulative time, target HR,
  plus a projected finish time.
- Target pace adjusts to the requested distance via the Riegel endurance model.
- Splits are negative by default (start slower, finish faster), averaging to target.
- All numbers derive from runs in `./data`; no generic tables.

**Stakeholders.** Single user (athlete). No multi-tenant, auth, or network concerns.

## 2. Architecture

Extends the existing hexagon; **no new ports or adapters** — this is a pure-domain
calculation surfaced through the existing query service and a new CLI command.

### Domain (new, in `runalytics/domain/`)

- **`Effort` enum** (`models.py` or `analysis.py`): `EASY`, `STEADY`, `TEMPO`.
- **`KilometerSplit`** dataclass (frozen): `index: int`, `distance_km: float`
  (segment length — last segment may be < 1.0), `pace_min_km: float`,
  `cumulative_seconds: float`.
- **`PacePlan`** dataclass (frozen): `effort: Effort`, `distance_km: float`,
  `target_pace_min_km: float`, `splits: list[KilometerSplit]`,
  `total_seconds: float`, `hr_target: float | None`, `split_pct: float`.
- **`analysis.plan_pace(runs, distance_km, effort, split_pct) -> PacePlan`** —
  pure function composing existing analysis:
  1. `pace_bands(runs)` → anchor pace for the chosen effort at the **average run
     distance** `d1 = mean(distance_km)`. Easy anchor = midpoint of
     `[easy_min, easy_max]`; steady = `steady`; tempo = `tempo`.
  2. **Riegel scale** to requested `d2`: `pace2 = pace1 · (d2/d1)^0.06`
     (derived from `T2 = T1·(d2/d1)^1.06`, `pace = T/d`). Constant `RIEGEL_EXPONENT = 1.06`.
  3. **Negative-split distribution** across `d2`: for a segment centered at distance
     fraction `x∈[0,1]`, `pace(x) = pace2 · (1 + s·(1 − 2x))`, `s = split_pct/100`.
     The distance-weighted mean equals `pace2` (∫(1−2x)dx over [0,1] = 0). Whole km
     segments plus a final partial segment for fractional distance.
  4. **Cumulative time** per segment = `Σ pace_i · distance_km_i · 60`; `total_seconds`
     is the last cumulative value.
  5. **HR target**: classify each historical run to its nearest effort band by
     `avg_pace_min_km`; `hr_target = mean(avg_heart_rate)` of runs in the chosen band
     (skip `None`); `None` if the band has no HR data.

### Services

- **`RecommendationService.pace_plan(distance_km, effort, split_pct) -> PacePlan`** —
  CQS **query**. Loads runs via the `ActivitySource` port; raises `NoActivitiesError`
  if empty; raises `InvalidDistanceError` for `distance_km <= 0`. Delegates math to
  `analysis.plan_pace`. Depends only on the port — unchanged dependency direction.

### CLI (`runalytics/cli/pace.py`, registered in `main.py`)

Thin Click command: parses args, calls `pace_plan`, renders a Rich table
(Km | Pace | Cumulative | HR) and a finish-time line. Catches `RunalyticsError`,
prints Rich error, exits non-zero. Formatting only — `format_pace`,
`format_duration`, and a `format_clock` (H:MM:SS cumulative) live in `cli/format.py`.

### Exceptions (`domain/exceptions.py`)

- **`InvalidDistanceError(RunalyticsError)`** — non-positive distance.

## 3. Technical Design

- **Run selection:** all runs in `./data`, no filtering (transparent; the slow hilly
  run is included by design).
- **Anchor distance:** mean of historical `distance_km`.
- **Riegel:** pace exponent `0.06`. Scales both up (longer→slower) and down
  (shorter→faster) silently — no extrapolation warning (per decision).
- **Splits:** linear ramp by distance, symmetric about target; `split_pct=0` yields
  even pace. Final partial km gets its own `KilometerSplit` with `distance_km < 1`.
- **HR:** nearest-band classification by run average pace; mean of available
  `avg_heart_rate`. Approximate by nature (see Risks).
- **Output (no verbose header, no extrapolation banner — per decision):**
  per-km table + projected finish time. HR column shows `—` when unavailable.

## 4. Non-Functional Requirements

- **Performance:** trivial — reuses already-loaded runs; O(distance + runs). No concern.
- **Determinism:** pure functions; identical inputs → identical plan. No randomness.
- **Dependencies:** none added; domain stays pure-Python (no pandas/numpy).
- **Types:** full hints, mypy strict, ruff clean (project gate).

## 5. Testing Strategy (TDD, co-located)

**`domain/test_analysis.py` (pure):**
- Riegel: requested 10 km → target slower than 5 km for same effort; monotonic in distance.
- `split_pct=0` → every whole-km pace equals target; distance-weighted mean == target.
- Negative split: km 1 pace > last km pace; mean ≈ target within tolerance.
- Fractional distance (7.5 km): 7 whole splits + one 0.5 km split; `total_seconds`
  == last cumulative; cumulative monotonic increasing.
- HR target: runs classified to nearest band; mean computed; `None` when band has no HR.
- Effort selection: easy/steady/tempo anchor on the correct band value.

**`services/test_recommendation_service.py`:** mock `ActivitySource`;
- `pace_plan` returns a `PacePlan` from history;
- raises `NoActivitiesError` on empty source;
- raises `InvalidDistanceError` for `0` / negative distance.

**`cli/test_pace.py`:** `click.testing.CliRunner` with an `App` wired to
`FakeActivitySource`; assert table renders, finish-time present, exit 0; error path
exits non-zero with a message.

## 6. Operations

CLI tool, no deployment/monitoring. Manual run: `runalytics pace 10 --effort easy`.
Rollback = revert commit. Conventional commit `feat:`.

## 7. Risks & Mitigations

- **Moving-pace vs average-pace mismatch (HR classification):** `PaceBands` are
  derived from per-second *moving* pace, while run `avg_pace_min_km` includes stops,
  so most runs sit slower than the moving bands. Nearest-band classification mitigates
  this (every run lands somewhere) but HR targets remain approximate. Documented;
  acceptable given sparse HR. Revisit when HR is denser.
- **Riegel extrapolation:** history is ~6–7.5 km; a 21 km request is extrapolated.
  User chose silent scaling (no warning). Riegel is conservative but unvalidated at
  range — accepted risk.
- **Small history:** 5 runs makes the anchor noisy. Same caveat as existing
  recommendations; not separately surfaced here.

## 8. Open Questions & Decisions

**Decided:** default-easy with `--effort`; negative splits (configurable `--split`,
default ±2%); Riegel scaling; anchor = effort band at avg distance; all runs (no
filtering); output = per-km pace + cumulative + finish time + observed HR; effort
limited to easy/steady/tempo; `runalytics pace <km>` with fractional km.

**Open:**
- HR classification fidelity (moving vs average pace) — revisit with denser HR.
- Whether `--split` should also accept a per-km step vs. the current linear ramp.
