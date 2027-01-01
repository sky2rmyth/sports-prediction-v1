from __future__ import annotations
import pickle

from NBA.model import NBAPregameModel
from NBA.predict import load_model as load_nba, add_recommendations as nba_recommendations
from NBA.team_aliases import resolve_team as resolve_nba_team
from FOOTBALL.model import FootballPregameModel
from FOOTBALL.predict import load_model as load_football, add_recommendations as football_recommendations
from FOOTBALL.team_aliases import resolve_team as resolve_football_team


def basketball_rows():
    return [
        {"date": f"2024-{month:02d}-{day:02d}", "home_team": f"NBA-{i%8}",
         "away_team": f"NBA-{(i+3)%8}", "home_score": 105 + i%20,
         "away_score": 98 + (i*3)%18}
        for i, (month, day) in enumerate(
            ((m, d) for m in range(1, 13) for d in range(1, 29)), 1)
    ]


def football_rows():
    scores = [(2,0),(1,1),(0,1),(3,1),(1,0),(0,0),(2,2),(1,2)]
    return [
        {"date": f"2024-{month:02d}-{day:02d}", "home_team": f"FB-{i%10}",
         "away_team": f"FB-{(i+4)%10}", "home_score": scores[i%8][0],
         "away_score": scores[i%8][1]}
        for i, (month, day) in enumerate(
            ((m, d) for m in range(1, 13) for d in range(1, 29)))
    ]


def test_nba_predict_entrypoint_loads_fitted_artifact_and_simulates(tmp_path):
    model = NBAPregameModel().fit(basketball_rows())
    path = tmp_path / "nba.pkl"
    path.write_bytes(pickle.dumps(model))
    loaded = load_nba(path)
    out = nba_recommendations(loaded.predict("NBA-1", "NBA-2", home_spread=-2.5,
                         total_line=220.5, simulations=1000, seed=7))
    assert out["sport"] == "NBA"
    assert out["trained_games"] >= 100
    assert 0 <= out["markets"]["home_handicap"]["home_cover"] <= 1
    assert 0 <= out["markets"]["total"]["over"] <= 1
    assert out["recommendations"]["winner"] in ("HOME", "AWAY")
    assert out["recommendations"]["handicap_lean"] in ("HOME", "AWAY")
    assert out["recommendations"]["handicap"] == "NO_PAIRED_ODDS"
    assert out["recommendations"]["total_lean"] in ("OVER", "UNDER")
    assert out["recommendations"]["total"] == "NO_PAIRED_ODDS"


def test_football_predict_entrypoint_loads_fitted_artifact_and_simulates(tmp_path):
    model = FootballPregameModel().fit(football_rows())
    path = tmp_path / "football.pkl"
    path.write_bytes(pickle.dumps(model))
    loaded = load_football(path)
    out = football_recommendations(loaded.predict("FB-1", "FB-2", asian_handicap_home=-0.25,
                         total_line=2.5, simulations=1000, seed=7))
    assert out["sport"] == "FOOTBALL"
    assert out["trained_games"] >= 100
    assert abs(sum(out["probabilities"].values()) - 1) < 1e-9
    assert abs(sum(out["markets"]["asian_handicap_home"][k] for k in ("full_win", "half_win", "push", "half_loss", "full_loss")) - 1) < 1e-9
    assert abs(sum(out["markets"]["total"][k] for k in ("full_win", "half_win", "push", "half_loss", "full_loss")) - 1) < 1e-9
    assert out["recommendations"]["1X2"] in ("HOME_WIN", "DRAW", "AWAY_WIN")
    assert out["recommendations"]["asian_handicap"] == out["recommendations"]["asian_handicap_model_lean"]
    assert out["recommendations"]["total_goals"] == out["recommendations"]["total_goals_model_lean"]



def test_nba_team_aliases_resolve_to_trained_team_ids_and_reject_unknown():
    model = NBAPregameModel()
    model._team("1610612738")
    assert resolve_nba_team(model, "Boston Celtics") == "1610612738"
    assert resolve_nba_team(model, "BOS") == "1610612738"
    assert resolve_nba_team(model, "波士顿凯尔特人") == "1610612738"
    try:
        resolve_nba_team(model, "Unknown Team")
    except ValueError:
        pass
    else:
        raise AssertionError("unknown NBA team must not silently create a neutral team state")


def test_football_team_resolution_rejects_unknown_labels():
    model = FootballPregameModel().fit(football_rows())
    assert resolve_football_team(model, "fb-1") == "FB-1"
    try:
        resolve_football_team(model, "not a team in this corpus")
    except ValueError:
        pass
    else:
        raise AssertionError("unknown football team must be rejected")
