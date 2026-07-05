from runalytics.adapters.strava_activity_type import classify, is_cardio
from runalytics.domain.models import ActivityType


def test_classify_sport_type_run_returns_run() -> None:
    assert classify("Run", "Run") == ActivityType.RUN


def test_classify_trail_and_virtual_run_return_run() -> None:
    assert classify("TrailRun", None) == ActivityType.RUN
    assert classify("VirtualRun", None) == ActivityType.RUN


def test_classify_weight_training_returns_strength() -> None:
    assert classify("WeightTraining", None) == ActivityType.STRENGTH


def test_classify_hiit_and_crossfit_return_functional() -> None:
    assert classify("Crossfit", None) == ActivityType.FUNCTIONAL
    assert classify("HighIntensityIntervalTraining", None) == ActivityType.FUNCTIONAL
    assert classify("Workout", None) == ActivityType.FUNCTIONAL


def test_classify_yoga_returns_mobility() -> None:
    assert classify("Yoga", None) == ActivityType.MOBILITY


def test_classify_pilates_returns_mobility() -> None:
    # Strava tags Pilates sport_type="Pilates" but coarse type="Workout".
    assert classify("Pilates", "Workout") == ActivityType.MOBILITY


def test_classify_physical_therapy_returns_strength() -> None:
    # PT is resistance-based rehab; coarse type="Workout" must not win.
    assert classify("PhysicalTherapy", "Workout") == ActivityType.STRENGTH


def test_classify_unknown_type_returns_other() -> None:
    assert classify("Ride", None) == ActivityType.OTHER
    assert classify("Kitesurf", None) == ActivityType.OTHER


def test_classify_prefers_sport_type_over_type() -> None:
    # sport_type is the newer, more granular field and wins over type.
    assert classify("WeightTraining", "Run") == ActivityType.STRENGTH


def test_classify_unmapped_sport_type_ignores_type() -> None:
    # A present-but-unmapped sport_type must NOT fall through to the coarse type.
    assert classify("Kitesurf", "Run") == ActivityType.OTHER


def test_classify_falls_back_to_type_when_sport_type_absent() -> None:
    assert classify(None, "Run") == ActivityType.RUN


def test_classify_missing_both_returns_other() -> None:
    assert classify(None, None) == ActivityType.OTHER


def test_classify_non_string_input_returns_other() -> None:
    # Untyped JSON may yield non-strings; must not raise.
    assert classify(42, {"nested": True}) == ActivityType.OTHER


def test_is_cardio_true_only_for_run() -> None:
    assert is_cardio(ActivityType.RUN) is True
    assert is_cardio(ActivityType.STRENGTH) is False
    assert is_cardio(ActivityType.FUNCTIONAL) is False
    assert is_cardio(ActivityType.MOBILITY) is False
    assert is_cardio(ActivityType.OTHER) is False
