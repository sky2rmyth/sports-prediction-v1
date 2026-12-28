"""Production-entrypoint smoke checks for independent model artifacts and simulations."""
from __future__ import annotations
import json, pickle
from pathlib import Path
from NBA.model import NBAPregameModel
from NBA.team_aliases import resolve_team as resolve_nba
from CBA.model import CBAPregameModel
from CBA.team_aliases import resolve_team as resolve_cba
from FOOTBALL.model import FootballPregameModel
from FOOTBALL.team_aliases import resolve_team as resolve_football
from SHARED.market_calibration import apply_market_calibration


def load_pickle(path, cls):
    with Path(path).open("rb") as f:
        model = pickle.load(f)
    if not isinstance(model, cls):
        raise TypeError(f"{path}: wrong model class")
    return model


def check_probabilities(probs, keys):
    if any(not 0 <= float(probs[k]) <= 1 for k in keys):
        raise AssertionError(f"probability out of range: {probs}")
    if abs(sum(float(probs[k]) for k in keys) - 1.0) > 1e-9:
        raise AssertionError(f"probabilities do not sum to one: {probs}")


def main():
    checks = {}

    nba = load_pickle("artifacts/NBA/model.pkl", NBAPregameModel)
    if nba.trained_games < 100:
        raise AssertionError("NBA artifact training count too small")
    expected_nba = {"home_advantage": 2.2, "ewma_alpha": 0.1,
                    "residual_alpha": 0.04, "elo_margin_factor": 0.015}
    for key, expected in expected_nba.items():
        if abs(float(getattr(nba, key)) - expected) > 1e-9:
            raise AssertionError(f"NBA production parameter {key}={getattr(nba, key)}; expected {expected}")
    nh, na = resolve_nba(nba, "Golden State Warriors"), resolve_nba(nba, "Los Angeles Lakers")
    nr = nba.predict(nh, na, home_spread=-4.5, total_line=225.5, simulations=2000, seed=991)
    nr = apply_market_calibration(nr)
    nr2 = apply_market_calibration(nba.predict(nh, na, home_spread=-4.5, total_line=225.5, simulations=2000, seed=991))
    check_probabilities(nr["probabilities"], ("home_win", "away_win", "tie"))
    if nr["simulation"]["iterations"] != 2000 or "mean_home_score" not in nr["simulation"] or "mean_away_score" not in nr["simulation"]:
        raise AssertionError("NBA production simulation did not produce paired score summaries")
    if nr["probabilities"] != nr2["probabilities"]:
        raise AssertionError("NBA simulation is not deterministic for a fixed seed")
    checks["NBA"] = {"trained_games": nba.trained_games, "production_parameters": expected_nba, "simulation_iterations": 2000, "score_pair_simulation": True}

    cba_payload = json.loads(Path("artifacts/CBA/model.json").read_text(encoding="utf-8"))
    cba = CBAPregameModel.from_dict(cba_payload)
    if cba.trained_games < 4000:
        raise AssertionError("CBA artifact training count too small")
    if abs(float(cba.residual_alpha) - 0.02) > 1e-9:
        raise AssertionError(f"CBA production residual_alpha={cba.residual_alpha}; expected reviewed value 0.02")
    ch, ca = resolve_cba(cba, "Beijing Ducks"), resolve_cba(cba, "Liaoning Flying Leopards")
    cr = cba.predict(ch, ca, home_spread=-4.5, total_line=190.5, simulations=2000, seed=992)
    cr = apply_market_calibration(cr)
    cr2 = apply_market_calibration(cba.predict(ch, ca, home_spread=-4.5, total_line=190.5, simulations=2000, seed=992))
    check_probabilities(cr["probabilities"], ("home_win", "away_win", "tie"))
    if cr["simulation"]["iterations"] != 2000 or "mean_home_score" not in cr["simulation"] or "mean_away_score" not in cr["simulation"]:
        raise AssertionError("CBA production simulation did not produce paired score summaries")
    if cr["probabilities"] != cr2["probabilities"]:
        raise AssertionError("CBA simulation is not deterministic for a fixed seed")
    checks["CBA"] = {"trained_games": cba.trained_games, "residual_alpha": cba.residual_alpha, "simulation_iterations": 2000, "score_pair_simulation": True}

    football = load_pickle("artifacts/FOOTBALL/model.pkl", FootballPregameModel)
    if football.trained_games < 100:
        raise AssertionError("football artifact training count too small")
    expected_football = {"ewma_alpha": 0.08, "home_advantage_log": 0.08,
                         "dc_rho": -0.03, "goal_dispersion": 10.0,
                         "probability_temperature": 1.0}
    for key, expected in expected_football.items():
        actual = getattr(football, key)
        if actual is None or abs(float(actual) - expected) > 1e-9:
            raise AssertionError(f"FOOTBALL production parameter {key}={actual}; expected {expected}")
    fh, fa = resolve_football(football, "Arsenal"), resolve_football(football, "Manchester United")
    fr = football.predict(fh, fa, asian_handicap_home=-0.5, total_line=2.5, simulations=2000, seed=993)
    fr = apply_market_calibration(fr)
    fr2 = apply_market_calibration(football.predict(fh, fa, asian_handicap_home=-0.5, total_line=2.5, simulations=2000, seed=993))
    check_probabilities(fr["probabilities"], ("home_win", "draw", "away_win"))
    if fr["probabilities"] != fr["probabilities_calibrated"]:
        raise AssertionError("football primary 1X2 probabilities are not calibrated probabilities")
    if fr["simulation"]["iterations"] != 2000 or fr["probabilities"] != fr2["probabilities"]:
        raise AssertionError("football simulation is not deterministic or did not run")
    checks["FOOTBALL"] = {"trained_games": football.trained_games, "production_parameters": expected_football, "simulation_iterations": 2000, "calibrated_probabilities_active": True,
                             "market_calibration": fr["market_calibration"]}

    print(json.dumps({"status": "PASS", "checks": checks}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
