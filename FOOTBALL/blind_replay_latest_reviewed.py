"""Blind replay of the latest reviewed football batch.

Predict phase reads only whitelisted pre-match fields from archived records.
It never accesses post_match, settlement, actual, review samples, or result files.
"""
from __future__ import annotations
import argparse, copy, json
from pathlib import Path
from FOOTBALL.predict import DEFAULT_MODEL, load_model, add_recommendations
from FOOTBALL.team_aliases import resolve_team
from FOOTBALL.research_accuracy_first import accuracy_first_directions

ROOT = Path(__file__).resolve().parents[1]
IDS = [f"FOOTBALL-{n:04d}" for n in range(409, 420)]
OUT = ROOT / "reports/backtest/FOOTBALL_BLIND_REPLAY_2026-12-31_PREDICTIONS.json"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--simulations", type=int, default=20000)
    args = parser.parse_args()
    production = load_model(DEFAULT_MODEL)
    temperature_candidate_model = copy.deepcopy(production)
    temperature_candidate_model.probability_temperature = 0.95
    goal_scale_candidate_model = copy.deepcopy(production)
    goal_scale_candidate_model.league_home_goals *= 1.00
    goal_scale_candidate_model.league_away_goals *= 1.15
    rows = []
    for match_id in IDS:
        path = ROOT / "historical_archive/predictions/FOOTBALL/records" / f"{match_id}.json"
        raw = json.loads(path.read_text(encoding="utf-8"))
        # Whitelist pre-match fields only. Do not access raw["post_match"] or result sources.
        identity = raw["identity"]
        markets = raw.get("markets") if isinstance(raw.get("markets"), dict) else {}
        page = markets.get("page") if isinstance(markets.get("page"), dict) else markets
        selection = page.get("automatic_line_selection") if isinstance(page.get("automatic_line_selection"), dict) else {}
        ah_obj = selection.get("asian_handicap") if isinstance(selection.get("asian_handicap"), dict) else {}
        total_obj = selection.get("total") if isinstance(selection.get("total"), dict) else {}
        ah_line = ah_obj.get("line")
        total_line = total_obj.get("line")
        # Flat legacy page snapshots: use explicit current-line fields only.
        current = page.get("current") if isinstance(page.get("current"), dict) else page
        if ah_line is None:
            for key in ("asian_handicap_home", "home_handicap", "home_signed_line"):
                if isinstance(current.get(key), (int, float)):
                    ah_line = float(current[key]); break
        if total_line is None:
            for key in ("total_line", "total"):
                if isinstance(current.get(key), (int, float)):
                    total_line = float(current[key]); break
        home_label, away_label = str(identity["home_team"]), str(identity["away_team"])
        home, away = resolve_team(production, home_label), resolve_team(production, away_label)
        seed = 20261231 + int(match_id[-4:])
        base = production.predict(home, away, asian_handicap_home=ah_line,
                                  total_line=total_line, simulations=args.simulations, seed=seed)
        base = add_recommendations(base, page_markets=page)
        accuracy_directions = accuracy_first_directions(base)
        cand = temperature_candidate_model.predict(home, away, asian_handicap_home=ah_line,
                                                    total_line=total_line, simulations=args.simulations, seed=seed+1)
        cand = add_recommendations(cand, page_markets=page)
        goal_cand = goal_scale_candidate_model.predict(
            home, away, asian_handicap_home=ah_line, total_line=total_line,
            simulations=args.simulations, seed=seed+2)
        goal_cand = add_recommendations(goal_cand, page_markets=page)
        def compact(result):
            keep = ("expected_home_goals", "expected_away_goals", "expected_total_goals",
                    "probabilities", "markets", "recommendations", "simulation",
                    "probability_diagnostics", "market_odds_validation")
            return {k: result[k] for k in keep if k in result}
        rows.append({
            "match_id": match_id,
            "competition": identity.get("competition"),
            "kickoff": identity.get("kickoff"),
            "home_team": home_label,
            "away_team": away_label,
            "input_lines": {"asian_handicap_home_signed": ah_line, "total": total_line},
            "pre_match_data_audit": {
                "page_extraction_status": raw.get("page_extraction", {}).get("extraction_status"),
                "page_extraction_missing_fields": raw.get("page_extraction", {}).get("missing_fields", []),
                "page_snapshot_present": bool(raw.get("page_extraction", {}).get("page_snapshot")),
                "context_keys_archived": sorted((raw.get("context") or {}).keys()),
                "forecast_feature_provenance_archived": bool(
                    raw.get("model", {}).get("feature_provenance")
                    or raw.get("model", {}).get("input_features")
                ),
                "model_input_contract": [
                    "home_team", "away_team", "asian_handicap_home", "total_line",
                    "simulations", "seed"
                ],
                "model_accepts_match_specific_stats": False,
            },
            "accuracy_first_directions": accuracy_directions,
            "production": compact(base),
            "candidate_temperature_095": compact(cand),
            "candidate_goal_mean_scale_home_1_00_away_1_15": compact(goal_cand),
        })
    report = {
        "status": "BLIND_PREDICTIONS_FROZEN",
        "batch": IDS,
        "prediction_generated_at_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        "production_artifact": "artifacts/FOOTBALL/model.pkl",
        "simulations_per_model_per_match": args.simulations,
        "candidate_temperature": 0.95,
        "candidate_goal_mean_scales": {"home": 1.00, "away": 1.15},
        "models_per_match": 3,
        "result_data_accessed": False,
        "matches": rows,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "matches": len(rows),
                      "simulations_per_model_per_match": args.simulations,
                      "result_data_accessed": False, "output": str(OUT)}, ensure_ascii=False))

if __name__ == "__main__":
    main()
