"""Compare line-matched research picks with verified outcomes after blind freeze."""
from __future__ import annotations
import argparse, json
from pathlib import Path
from FOOTBALL.model import _settlement_bucket

BUCKETS=("full_win","half_win","push","half_loss","full_loss","pass")
INVERT={"full_win":"full_loss","half_win":"half_loss","push":"push",
        "half_loss":"half_win","full_loss":"full_win"}
UNITS={"full_win":1.0,"half_win":0.5,"push":0.0,"half_loss":-0.5,"full_loss":-1.0}
PASS={"PASS","PASS_MODEL_MARKET_DIVERGENCE","NO_VALUE","NO_ODDS","UNAVAILABLE",None}


def settle_pick(market, pick, home, away, line):
    if pick in PASS or line is None: return "pass"
    if market=="asian_handicap":
        if pick=="HOME": return _settlement_bucket(home-away,float(line))
        if pick=="AWAY": return _settlement_bucket(away-home,-float(line))
    elif market=="total":
        over=_settlement_bucket(home+away,-float(line))
        if pick=="OVER": return over
        if pick=="UNDER": return INVERT[over]
    return "pass"


def summarize(items, key):
    counts={b:0 for b in BUCKETS}
    pnl=0.0
    for row in items:
        bucket=row[key]
        counts[bucket]+=1
        if bucket!="pass": pnl+=UNITS[bucket]
    return {"settlements":counts,"net_units_flat_stake":pnl,
            "actionable":len(items)-counts["pass"],"matches":len(items)}


def run(prediction_path, comparison_path, records_root):
    predictions=json.loads(Path(prediction_path).read_text(encoding="utf-8"))
    comparison=json.loads(Path(comparison_path).read_text(encoding="utf-8"))
    if predictions.get("status")!="BLIND_PREDICTIONS_FROZEN" or predictions.get("result_data_accessed") is not False:
        raise ValueError("research comparison requires a frozen blind-prediction artifact")
    actual={r["match_id"]:(int(r["home_score"]),int(r["away_score"]))
            for r in comparison["actual_results"]}
    old={r["match_id"]:r for r in comparison["per_match"]}
    rows=[]
    for match in predictions["matches"]:
        mid=match["match_id"]
        if mid not in actual: raise ValueError(f"verified result missing for {mid}")
        home,away=actual[mid]
        pred=match["production"]
        rec=pred.get("recommendations",{})
        goal_pred=match.get("candidate_goal_mean_scale_home_1_00_away_1_15",{})
        goal_rec=goal_pred.get("recommendations",{})
        oldrow=old[mid]
        accuracy=match.get("accuracy_first_directions", {})
        accuracy_1x2=accuracy.get("one_x_two", {}).get("direction")
        accuracy_ah=accuracy.get("asian_handicap", {}).get("direction")
        accuracy_total=accuracy.get("total_goals", {}).get("direction")
        line_ah=match["input_lines"].get("asian_handicap_home_signed")
        line_total=match["input_lines"].get("total")
        actual_result="HOME_WIN" if home>away else "AWAY_WIN" if home<away else "DRAW"
        new_1x2=rec.get("1X2")
        old_1x2=oldrow.get("one_x_two_pick")
        rows.append({
          "match_id":mid,"fixture":f'{match["home_team"]} vs {match["away_team"]}',
          "actual_score":f"{home}-{away}","actual_total":home+away,
          "one_x_two":{"old_pick":old_1x2,"new_pick":new_1x2,
                       "goal_candidate_pick":goal_rec.get("1X2"),
                       "accuracy_first_direction":accuracy_1x2,
                       "actual":actual_result,"old_correct":old_1x2==actual_result,
                       "new_correct":new_1x2==actual_result,
                       "goal_candidate_correct":goal_rec.get("1X2")==actual_result,
                       "accuracy_first_correct":accuracy_1x2==actual_result},
          "asian_handicap":{"home_signed_line":line_ah,
             "old_pick":oldrow.get("asian_handicap_pick"),"new_pick":rec.get("asian_handicap"),
             "old_settlement":settle_pick("asian_handicap",oldrow.get("asian_handicap_pick"),home,away,line_ah),
             "new_settlement":settle_pick("asian_handicap",rec.get("asian_handicap"),home,away,line_ah),
             "goal_candidate_pick":goal_rec.get("asian_handicap"),
             "goal_candidate_settlement":settle_pick("asian_handicap",goal_rec.get("asian_handicap"),home,away,line_ah),
             "goal_candidate_expected_roi":goal_rec.get("asian_handicap_expected_roi"),
             "accuracy_first_direction":accuracy_ah,
             "accuracy_first_settlement":settle_pick("asian_handicap",accuracy_ah,home,away,line_ah),
             "new_expected_roi":rec.get("asian_handicap_expected_roi"),
             "odds_validation":{k:v for k,v in pred.get("market_odds_validation",{}).items() if k.startswith("asian_handicap")}},
          "total_goals":{"line":line_total,
             "old_pick":oldrow.get("total_pick"),"new_pick":rec.get("total_goals"),
             "old_settlement":settle_pick("total",oldrow.get("total_pick"),home,away,line_total),
             "new_settlement":settle_pick("total",rec.get("total_goals"),home,away,line_total),
             "goal_candidate_pick":goal_rec.get("total_goals"),
             "goal_candidate_settlement":settle_pick("total",goal_rec.get("total_goals"),home,away,line_total),
             "goal_candidate_expected_roi":goal_rec.get("total_goals_expected_roi"),
             "accuracy_first_direction":accuracy_total,
             "accuracy_first_settlement":settle_pick("total",accuracy_total,home,away,line_total),
             "new_expected_roi":rec.get("total_goals_expected_roi"),
             "odds_validation":{k:v for k,v in pred.get("market_odds_validation",{}).items() if k.startswith("total")}},
        })
    old_ah=[{"old":r["asian_handicap"]["old_settlement"]} for r in rows]
    new_ah=[{"new":r["asian_handicap"]["new_settlement"]} for r in rows]
    old_total=[{"old":r["total_goals"]["old_settlement"]} for r in rows]
    new_total=[{"new":r["total_goals"]["new_settlement"]} for r in rows]
    goal_ah=[{"goal":r["asian_handicap"]["goal_candidate_settlement"]} for r in rows]
    goal_total=[{"goal":r["total_goals"]["goal_candidate_settlement"]} for r in rows]
    return {
      "status":"RESEARCH_BLIND_REPLAY_COMPARED_AFTER_FREEZE",
      "prediction_status":predictions["status"],
      "prediction_result_data_accessed":predictions["result_data_accessed"],
      "matches":len(rows),
      "goal_candidate_scales":{"home":1.00,"away":1.15},
      "one_x_two":{"old_correct":sum(r["one_x_two"]["old_correct"] for r in rows),
                   "new_correct":sum(r["one_x_two"]["new_correct"] for r in rows),
                   "goal_candidate_correct":sum(r["one_x_two"]["goal_candidate_correct"] for r in rows),
                   "accuracy_first_correct":sum(r["one_x_two"]["accuracy_first_correct"] for r in rows),
                   "accuracy_unchanged_by_odds_filter":all(r["one_x_two"]["old_pick"]==r["one_x_two"]["new_pick"] for r in rows)},
      "asian_handicap":{"old":summarize(old_ah,"old"),"line_filtered_production":summarize(new_ah,"new"),
                        "goal_scale_candidate":summarize(goal_ah,"goal")},
      "total_goals":{"old":summarize(old_total,"old"),"line_filtered_production":summarize(new_total,"new"),
                     "goal_scale_candidate":summarize(goal_total,"goal"),
                     "accuracy_first":summarize([{"direction":r["total_goals"]["accuracy_first_settlement"]} for r in rows],"direction")},
      "accuracy_first_asian_handicap":summarize(
          [{"direction":r["asian_handicap"]["accuracy_first_settlement"]} for r in rows],"direction"),
      "input_audit_summary":{
          "partial_input_matches":sum(bool(r.get("pre_match_data_audit",{}).get("page_extraction_status")=="PARTIAL_MODEL_INPUT") for r in predictions["matches"]),
          "matches_without_archived_feature_provenance":sum(not bool(r.get("pre_match_data_audit",{}).get("forecast_feature_provenance_archived")) for r in predictions["matches"]),
          "model_accepts_match_specific_stats":False
      },
      "per_match":rows,
      "limitations":["11 fixtures are a targeted diagnostic batch, not a promotion-grade holdout.",
                     "Odds-line filtering corrects price comparability; it does not itself improve goal or 1X2 forecasts.",
                     "PASS/NO_VALUE are counted separately and are not treated as wins."]
    }


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--predictions",required=True)
    p.add_argument("--comparison",required=True)
    p.add_argument("--records-root",default="historical_archive/predictions/FOOTBALL/records")
    p.add_argument("--report",default="reports/research/FOOTBALL_BLIND_MARKET_REVIEW.json")
    a=p.parse_args()
    result=run(a.predictions,a.comparison,a.records_root)
    out=Path(a.report);out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:result[k] for k in ("status","matches","goal_candidate_scales","one_x_two","asian_handicap","total_goals")},ensure_ascii=False,indent=2))


if __name__=="__main__": main()
