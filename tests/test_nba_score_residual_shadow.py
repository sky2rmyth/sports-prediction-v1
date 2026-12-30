from NBA.score_residual_shadow import CANDIDATE, forecast_pair, validate_pair
from NBA.model import NBAPregameModel


def test_shadow_pair_recomputes_all_probabilities_and_keeps_mc_paired():
    model = NBAPregameModel().fit([
        {"date": f"2026-01-{day:02d}", "home_team": "A", "away_team": "B",
         "home_score": 112 + day % 3, "away_score": 108 + day % 4}
        for day in range(1, 20)
    ])
    result = forecast_pair(model, "A", "B", home_spread=-2.5, total_line=220.5,
                           simulations=1000, seed=42, offsets=CANDIDATE)
    validate_pair(result, 1000)
    assert result["baseline"]["simulation"]["iterations"] == 1000
    assert result["candidate"]["simulation"]["iterations"] == 1000
    assert result["candidate"]["projected_home_score"] < result["baseline"]["projected_home_score"]
    assert result["candidate"]["projected_away_score"] < result["baseline"]["projected_away_score"]
    assert result["candidate"]["markets"]["total"]["over"] < result["baseline"]["markets"]["total"]["over"]
