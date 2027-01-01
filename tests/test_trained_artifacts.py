"""Smoke tests against the real trained artifacts committed to main."""
import json
from pathlib import Path

from CBA.predict import DEFAULT_MODEL as CBA_MODEL, load_model as load_cba, add_recommendations as cba_recommendations
from NBA.predict import DEFAULT_MODEL as NBA_MODEL, load_model as load_nba, add_recommendations as nba_recommendations
from FOOTBALL.predict import DEFAULT_MODEL as FOOTBALL_MODEL, load_model as load_football, add_recommendations as football_recommendations


ROOT = Path(__file__).resolve().parents[1]


def assert_training_count_is_current_floor(sport, trained_games):
    # Incremental verified reviews increase these counts. Exact count integrity
    # is enforced by update_candidate_models_with_reviews against its ledger;
    # this smoke test only guards against loading an older pre-review artifact.
    minimum = {"NBA": 40508, "CBA": 4370, "FOOTBALL": 90060}[sport]
    assert trained_games >= minimum, (
        f"{sport} artifact is older than the verified baseline: "
        f"{trained_games} < {minimum}"
    )

def test_real_cba_artifact_loads_and_returns_all_market_directions():
    model = load_cba(CBA_MODEL)
    assert model.trained_games >= 4000
    home, away = list(model.teams)[:2]
    result = cba_recommendations(model.predict(
        home, away, home_spread=-2.5, total_line=200.5, simulations=1000, seed=12
    ))
    assert result["recommendations"]["winner"] in ("HOME", "AWAY")
    assert result["recommendations"]["handicap"] == "NO_PAIRED_ODDS"
    assert result["recommendations"]["total"] == "NO_PAIRED_ODDS"


def test_real_nba_artifact_loads_and_returns_all_market_directions():
    model = load_nba(NBA_MODEL)
    assert_training_count_is_current_floor("NBA", model.trained_games)
    assert model.ewma_alpha == 0.1
    assert model.home_advantage == 2.2
    assert model.residual_alpha == 0.04
    assert model.elo_margin_factor == 0.015
    home, away = list(model.teams)[:2]
    result = nba_recommendations(model.predict(
        home, away, home_spread=-2.5, total_line=220.5, simulations=1000, seed=12
    ))
    assert result["recommendations"]["winner"] in ("HOME", "AWAY")
    assert result["recommendations"]["handicap"] == "NO_PAIRED_ODDS"
    assert result["recommendations"]["total"] == "NO_PAIRED_ODDS"


def test_real_football_artifact_loads_and_returns_all_market_directions():
    model = load_football(FOOTBALL_MODEL)
    assert_training_count_is_current_floor("FOOTBALL", model.trained_games)
    assert model.goal_dispersion == 10.0
    assert model.probability_temperature == 1.0
    assert 0.8 <= model.probability_temperature <= 1.2
    assert model.ewma_alpha == 0.08
    home, away = list(model.teams)[:2]
    result = football_recommendations(model.predict(
        home, away, asian_handicap_home=-0.25, total_line=2.5,
        simulations=1000, seed=12
    ))
    assert result["recommendations"]["1X2"] in ("HOME_WIN", "DRAW", "AWAY_WIN")
    assert result["recommendations"]["asian_handicap"] == result["recommendations"]["asian_handicap_model_lean"]
    assert result["recommendations"]["total_goals"] == result["recommendations"]["total_goals_model_lean"]


def test_cba_production_artifact_uses_clean_verified_residual_candidate():
    model = load_cba(CBA_MODEL)
    assert_training_count_is_current_floor("CBA", model.trained_games)
    assert model.ewma_alpha == 0.22
    cba_backtest = json.loads((ROOT / "reports" / "backtest" / "CBA.json").read_text(encoding="utf-8"))
    assert model.home_advantage == cba_backtest["final_model_score_parameters"]["home_advantage"]
    assert model.elo_margin_factor == 0.023
    assert model.residual_alpha == 0.02
    assert isinstance(model.score_bias, (int, float))
    assert model.total_probability_shrinkage == 0.5
