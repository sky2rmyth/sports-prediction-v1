"""Research-only chronological calibration of football goal means.

This module never loads or writes the production artifact. It selects a
multiplicative goal-prior scale on a calibration window and evaluates it on
a later untouched outer holdout.
"""
from __future__ import annotations
import argparse, copy, json, math
from itertools import groupby
from pathlib import Path
from FOOTBALL.model import FootballPregameModel
from SHARED.walk_forward_eval import load_games

CLASSES = ("home_win", "draw", "away_win")
PRODUCTION_PARAMS = {
    "home_advantage_log": 0.08, "ewma_alpha": 0.08, "dc_rho": -0.03,
    "probability_temperature": 1.0, "max_goals": 12, "goal_dispersion": 10.0,
}
HOME_SCALE_GRID = (0.75, 0.85, 0.925, 1.0, 1.075, 1.15)
AWAY_SCALE_GRID = (0.85, 0.925, 1.0, 1.075, 1.15, 1.225, 1.30)
SCALE_PAIRS = tuple((h, a) for h in HOME_SCALE_GRID for a in AWAY_SCALE_GRID)


def scaled_forecast(model, home, away, home_scale, away_scale, simulations=1000, run_monte_carlo=False):
    """Temporarily scale goal priors and restore them before the next fixture/update."""
    base_home = model.league_home_goals
    base_away = model.league_away_goals
    try:
        model.league_home_goals = base_home * home_scale
        model.league_away_goals = base_away * away_scale
        return model.predict(home, away, simulations=simulations, seed=20261231,
                             exact_only=not run_monte_carlo)
    finally:
        # Restore before the next fixture and before any actual-result update.
        model.league_home_goals = base_home
        model.league_away_goals = base_away


def actual_class(game):
    if game["home_score"] > game["away_score"]: return "home_win"
    if game["home_score"] < game["away_score"]: return "away_win"
    return "draw"


def total_pmf(matrix):
    out = [0.0] * (2 * len(matrix) - 1)
    for h, row in enumerate(matrix):
        for a, probability in enumerate(row): out[h+a] += float(probability)
    return out


def metrics(rows):
    if not rows: raise ValueError("empty evaluation window")
    n=len(rows); wll=wb= tll=sll=mae=0.0; tn=sn=correct=0
    by_class={k:{"n":0,"log_loss":0.0,"brier":0.0} for k in CLASSES}
    for r in rows:
        p, actual=r["probabilities"],r["actual_class"]
        wll -= math.log(max(1e-15,p[actual]))
        wb += sum((p[k]-(1.0 if k==actual else 0.0))**2 for k in CLASSES)
        correct += max(CLASSES,key=lambda k:p[k])==actual
        by_class[actual]["n"] += 1
        by_class[actual]["log_loss"] -= math.log(max(1e-15,p[actual]))
        by_class[actual]["brier"] += sum((p[k]-(1.0 if k==actual else 0.0))**2 for k in CLASSES)
        total=int(r["actual_total"]); pmf=r["total_pmf"]
        if total < len(pmf): tll -= math.log(max(1e-15,pmf[total])); tn += 1
        h,a=int(r["actual_home"]),int(r["actual_away"]); matrix=r["score_matrix"]
        if h<len(matrix) and a<len(matrix[h]): sll -= math.log(max(1e-15,float(matrix[h][a]))); sn += 1
        mae += (abs(r["expected_home"]-h)+abs(r["expected_away"]-a))/2.0
    for v in by_class.values():
        if v["n"]:
            v["log_loss"]/=v["n"]; v["brier"]/=v["n"]
    return {"games":n,"accuracy":correct/n,"one_x_two_log_loss":wll/n,
            "one_x_two_brier":wb/n,"total_goals_log_loss":tll/tn if tn else None,
            "total_goals_coverage":tn/n,"exact_score_log_loss":sll/sn if sn else None,
            "exact_score_coverage":sn/n,"score_mae_per_team":mae/n,
            "by_actual_result":by_class}


def _row(game,pred,date):
    matrix=pred["score_matrix"]
    return {"date":str(date),"actual_class":actual_class(game),
            "actual_home":int(game["home_score"]),"actual_away":int(game["away_score"]),
            "actual_total":int(game["home_score"])+int(game["away_score"]),
            "probabilities":{k:float(pred["probabilities"][k]) for k in CLASSES},
            "score_matrix":matrix,"total_pmf":total_pmf(matrix),
            "expected_home":float(pred["expected_home_goals"]),
            "expected_away":float(pred["expected_away_goals"])}


def forecast_rows(model, rows, home_scale, away_scale, simulations, run_monte_carlo=False):
    outputs=[]
    for date, it in groupby(rows,key=lambda x:x["date"]):
        day=list(it)
        for g in day:
            p=scaled_forecast(model,str(g["home_team"]),str(g["away_team"]),home_scale,away_scale,
                              simulations,run_monte_carlo)
            outputs.append(_row(g,p,date))
        model.fit(day)  # no same-date result updates an earlier same-date forecast
    return outputs,model


def calibration_rows(model, rows, scale_pairs, simulations):
    collected={pair:[] for pair in scale_pairs}
    for date,it in groupby(rows,key=lambda x:x["date"]):
        day=list(it)
        for g in day:
            for home_scale,away_scale in scale_pairs:
                p=scaled_forecast(model,str(g["home_team"]),str(g["away_team"]),
                                  home_scale,away_scale,simulations,False)
                collected[(home_scale,away_scale)].append(_row(g,p,date))
        model.fit(day)
    return collected,model


def run(input_path, simulations=1000):
    games=load_games(input_path)
    outer_date=games[max(100,int(len(games)*0.70))]["date"]
    pre_outer=[g for g in games if g["date"]<outer_date]
    outer=[g for g in games if g["date"]>=outer_date]
    calibration_date=pre_outer[max(100,int(len(pre_outer)*0.90))]["date"]
    train=[g for g in pre_outer if g["date"]<calibration_date]
    calibration=[g for g in pre_outer if g["date"]>=calibration_date]
    if len(train)<1000 or len(calibration)<500 or len(outer)<500:
        raise ValueError("insufficient chronological train/calibration/outer-holdout data")
    model=FootballPregameModel(**PRODUCTION_PARAMS).fit(train)
    cal_rows,model=calibration_rows(model,calibration,SCALE_PAIRS,simulations)
    cal_metrics={f"{h:.3f}/{a:.3f}":metrics(v) for (h,a),v in cal_rows.items()}
    baseline_cal=metrics(cal_rows[(1.0,1.0)])
    def objective(pair):
        values=metrics(cal_rows[pair])
        return (values["one_x_two_log_loss"]/baseline_cal["one_x_two_log_loss"]
                + values["exact_score_log_loss"]/baseline_cal["exact_score_log_loss"]
                + values["total_goals_log_loss"]/baseline_cal["total_goals_log_loss"])/3.0
    # Do not choose a goal-scale candidate that already worsens score MAE
    # on the calibration window; keep the no-change baseline eligible.
    eligible=[pair for pair in SCALE_PAIRS
              if metrics(cal_rows[pair])["score_mae_per_team"]
              <= baseline_cal["score_mae_per_team"] + 1e-12]
    if not eligible:
        eligible=[(1.0,1.0)]
    selected=min(eligible,key=objective)
    selected_calibration=metrics(cal_rows[selected])
    baseline_model=copy.deepcopy(model); candidate_model=copy.deepcopy(model)
    base_rows,baseline_model=forecast_rows(baseline_model,outer,1.0,1.0,simulations,True)
    cand_rows,candidate_model=forecast_rows(candidate_model,outer,selected[0],selected[1],simulations,True)
    base=metrics(base_rows); cand=metrics(cand_rows)
    keys=("one_x_two_log_loss","one_x_two_brier","total_goals_log_loss",
          "exact_score_log_loss","score_mae_per_team")
    delta={k:cand[k]-base[k] for k in keys}
    guardrails={"one_x_two_log_loss_not_worse":delta["one_x_two_log_loss"]<=0,
                "one_x_two_brier_not_worse":delta["one_x_two_brier"]<=0,
                "exact_score_log_loss_not_worse":delta["exact_score_log_loss"]<=0,
                "score_mae_not_worse":delta["score_mae_per_team"]<=0}
    return {
      "status":"RESEARCH_CANDIDATE_EVALUATED","production_artifact_modified":False,
      "production_parameters_modified":False,
      "method":"chronological 63/7/30 split; calibration-only goal-mean scale search; untouched outer holdout; date-grouped prequential updates",
      "input":input_path,"games":{"total":len(games),"train":len(train),
      "calibration":len(calibration),"outer_holdout":len(outer)},
      "date_ranges":{"train":[train[0]["date"],train[-1]["date"]],
      "calibration":[calibration[0]["date"],calibration[-1]["date"]],
      "outer_holdout":[outer[0]["date"],outer[-1]["date"]]},
      "monte_carlo_iterations_per_outer_holdout_fixture_per_model":simulations,
      "calibration_probability_method":"exact score matrix; no Monte Carlo noise in parameter selection",
      "candidate_search":{"parameters":["home_goal_prior_scale","away_goal_prior_scale"],
      "home_scale_grid":list(HOME_SCALE_GRID),"away_scale_grid":list(AWAY_SCALE_GRID),
      "selected_home_scale":selected[0],"selected_away_scale":selected[1],
      "selection_objective":"minimum equal-weight relative 1X2, exact-score and total-goals log loss among candidates with calibration score-MAE no worse than baseline",
      "calibration_score_mae_guardrail":"candidate <= baseline + 1e-12",
      "eligible_candidate_count":len(eligible),
      "calibration_baseline":baseline_cal,"calibration_selected":selected_calibration,
      "all_scale_metrics":cal_metrics},
      "outer_holdout":{"production_baseline":base,"research_candidate":cand,
      "candidate_minus_baseline":delta,"guardrails":guardrails,
      "total_goals_log_loss_improved":delta["total_goals_log_loss"]<0,
      "research_candidate_promising":delta["total_goals_log_loss"]<0 and all(guardrails.values()),
      "market_validation":"NOT_EVALUATED: verified historical Asian handicap and totals lines/prices are not joined to every outer-holdout fixture"},
      "limitations":[
       "Only separate home/away global goal-prior scales are changed; team news, lineups, rest and league-specific effects are not addressed.",
       "This is research evidence, not production promotion approval.",
       "No historical Asian handicap or totals ROI claim is possible without verified pregame lines and prices joined fixture-by-fixture."
      ]}


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--input",required=True)
    p.add_argument("--report",default="reports/research/FOOTBALL_GOAL_MEAN_CALIBRATION.json")
    p.add_argument("--simulations",type=int,default=1000)
    a=p.parse_args(); result=run(a.input,a.simulations)
    out=Path(a.report); out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"status":result["status"],
      "selected_home_scale":result["candidate_search"]["selected_home_scale"],
      "selected_away_scale":result["candidate_search"]["selected_away_scale"],
      "games":result["games"],"candidate_minus_baseline":result["outer_holdout"]["candidate_minus_baseline"],
      "research_candidate_promising":result["outer_holdout"]["research_candidate_promising"]},
      ensure_ascii=False,indent=2))


if __name__=="__main__": main()
