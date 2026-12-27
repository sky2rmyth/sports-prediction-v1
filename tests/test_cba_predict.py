from CBA.predict import DEFAULT_MODEL, load_model, add_recommendations as cba_recommendations
from CBA.team_aliases import resolve_team as resolve_cba_team

def test_trained_cba_v1_artifact_loads_and_predicts():
    model = load_model(DEFAULT_MODEL)
    assert model.trained_games >= 4347
    assert 0.0 < model.elo_margin_factor < 0.1
    result = cba_recommendations(model.predict(
        "Beijing Ducks", "Guangdong Southern Tigers",
        home_spread=-3.5, total_line=201.5,
        simulations=1000, seed=20261220,
    ))
    assert result["sport"] == "CBA"
    assert result["simulation"]["iterations"] == 1000
    assert 0.0 <= result["probabilities"]["home_win"] <= 1.0
    assert 0.0 <= result["markets"]["home_handicap"]["home_cover"] <= 1.0
    assert 0.0 <= result["markets"]["total"]["over"] <= 1.0
    assert result["recommendations"]["winner"] in ("HOME", "AWAY")
    assert result["recommendations"]["handicap_lean"] in ("HOME", "AWAY")
    assert result["recommendations"]["handicap"] == "NO_PAIRED_ODDS"
    assert result["recommendations"]["total_lean"] in ("OVER", "UNDER")
    assert result["recommendations"]["total"] == "NO_PAIRED_ODDS"



def test_chinese_cba_team_alias_resolves_against_trained_artifact():
    model = load_model(DEFAULT_MODEL)
    assert resolve_cba_team(model, "广东宏远") == "Guangdong Southern Tigers"
