import pytest

from CBA.model import CBAPregameModel


@pytest.mark.parametrize("exact_probabilities,simulations", [(False, 5000), (True, 1000)])
def test_total_probability_shrinkage_applies_to_production_and_exact_paths(
    exact_probabilities, simulations
):
    model = CBAPregameModel(total_probability_shrinkage=0.5)
    prediction = model.predict(
        "Home", "Away",
        total_line=200.0,
        simulations=simulations,
        seed=20261231,
        exact_probabilities=exact_probabilities,
    )

    calibration = prediction["simulation"]["total_probability_calibration"]
    raw = calibration["raw_over"]
    calibrated = calibration["calibrated_over"]

    assert calibrated == pytest.approx(0.5 + 0.5 * (raw - 0.5))
    assert prediction["markets"]["total"]["over"] == pytest.approx(calibrated)
    assert prediction["markets"]["total"]["under"] == pytest.approx(1.0 - calibrated)
    assert prediction["markets"]["total"]["raw_over"] == pytest.approx(raw)


def test_total_probability_shrinkage_one_preserves_raw_monte_carlo_probability():
    model = CBAPregameModel(total_probability_shrinkage=1.0)
    prediction = model.predict(
        "Home", "Away",
        total_line=200.0,
        simulations=5000,
        seed=20261231,
    )

    calibration = prediction["simulation"]["total_probability_calibration"]
    assert calibration["calibrated_over"] == pytest.approx(calibration["raw_over"])


def test_total_probability_shrinkage_zero_returns_neutral_total_probability():
    model = CBAPregameModel(total_probability_shrinkage=0.0)
    prediction = model.predict(
        "Home", "Away",
        total_line=200.0,
        simulations=5000,
        seed=20261231,
    )

    assert prediction["markets"]["total"]["over"] == pytest.approx(0.5)
    assert prediction["markets"]["total"]["under"] == pytest.approx(0.5)
