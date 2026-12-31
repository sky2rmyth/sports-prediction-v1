from FOOTBALL.research_goal_mean_calibration import HOME_SCALE_GRID, AWAY_SCALE_GRID, total_pmf, scaled_forecast
from FOOTBALL.model import FootballPregameModel


def test_separate_scale_grids_contain_production_and_are_bounded():
    assert 1.0 in HOME_SCALE_GRID and 1.0 in AWAY_SCALE_GRID
    assert min(HOME_SCALE_GRID) >= 0.7 and max(HOME_SCALE_GRID) <= 1.3
    assert min(AWAY_SCALE_GRID) >= 0.7 and max(AWAY_SCALE_GRID) <= 1.5


def test_total_goal_distribution_sums_to_one():
    pmf = total_pmf([[0.25, 0.25], [0.25, 0.25]])
    assert len(pmf) == 3
    assert abs(sum(pmf) - 1.0) < 1e-12


def test_candidate_forecast_does_not_mutate_training_state():
    model = FootballPregameModel().fit([
        {"date":"2020-01-01","home_team":"A","away_team":"B","home_score":2,"away_score":1},
        {"date":"2020-01-02","home_team":"B","away_team":"A","home_score":1,"away_score":1},
    ])
    before = (model.league_home_goals, model.league_away_goals, model.trained_games)
    baseline = scaled_forecast(model, "A", "B", 1.0, 1.0)
    higher = scaled_forecast(model, "A", "B", 1.2, 1.2)
    assert before == (model.league_home_goals, model.league_away_goals, model.trained_games)
    assert higher["expected_total_goals"] > baseline["expected_total_goals"]
