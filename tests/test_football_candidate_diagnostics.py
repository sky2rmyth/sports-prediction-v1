from FOOTBALL.compare_current_season_candidate import (
    diagnostic_slices,
    paired_date_cluster_bootstrap,
)


def _row(date, competition, actual, correct, loss, score_loss, score_mae):
    probs = {
        "home_win": 0.8 if actual == "home_win" and correct else 0.1,
        "draw": 0.8 if actual == "draw" and correct else 0.1,
        "away_win": 0.8 if actual == "away_win" and correct else 0.1,
    }
    if not correct:
        probs[actual] = 0.1
        other = next(k for k in probs if k != actual)
        probs[other] = 0.8
    total = sum(probs.values())
    probs = {k: v / total for k, v in probs.items()}
    return {
        "date": date,
        "competition": competition,
        "actual": actual,
        "probabilities": probs,
        "score_mae": score_mae,
        "exact_score_logloss": score_loss,
    }


def test_date_cluster_bootstrap_resamples_whole_dates_deterministically():
    candidate = [0.8, 0.9, 0.7]
    baseline = [1.0, 1.0, 1.0]
    dates = ["2026-01-01", "2026-01-01", "2026-01-02"]
    result = paired_date_cluster_bootstrap(candidate, baseline, dates, iterations=200, seed=7)
    assert result["dates"] == 2
    assert result["games"] == 3
    assert result["mean_delta_candidate_minus_production"] < 0
    assert result["ci_95"][1] < 0


def test_diagnostic_slices_report_competition_and_actual_outcome():
    candidate = [
        _row(f"2026-01-{i:02d}", "League A", "home_win", True, 0.5, 2.0, 0.8)
        for i in range(1, 41)
    ]
    baseline = [
        _row(f"2026-01-{i:02d}", "League A", "home_win", False, 1.0, 2.5, 0.9)
        for i in range(1, 41)
    ]
    result = diagnostic_slices(candidate, baseline)
    assert "League A" in result["by_competition_min_30_games"]
    assert "home_win" in result["by_actual_outcome_min_30_games"]
    assert result["by_competition_min_30_games"]["League A"]["candidate_minus_production"]["multiclass_log_loss"] < 0
