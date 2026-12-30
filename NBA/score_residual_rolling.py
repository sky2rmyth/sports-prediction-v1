"""NBA rolling score-residual audit with date-safe calibration and untouched holdout."""
from __future__ import annotations
import argparse, json, math, random
from collections import defaultdict
from itertools import groupby
from pathlib import Path
from NBA.model import NBAPregameModel
from SHARED.walk_forward_eval import load_games

def predict_day(model, rows, simulations, seed):
    out=[]
    for i,g in enumerate(rows):
        p=model.predict(str(g["home_team"]),str(g["away_team"]),
                        simulations=simulations,seed=seed+i,exact_probabilities=False)
        out.append({"date":g["date"],"home":str(g["home_team"]),"away":str(g["away_team"]),
                    "actual_home":float(g["home_score"]),"actual_away":float(g["away_score"]),
                    "pred_home":float(p["projected_home_score"]),
                    "pred_away":float(p["projected_away_score"]),
                    "margin_sd":float(p["uncertainty"]["margin_sd"]),
                    "total_sd":float(p["uncertainty"]["total_sd"]),
                    "mc_iterations":int(p["simulation"]["iterations"])})
    return out

def walk(model, rows, simulations, seed):
    out=[]
    for d,it in groupby(rows,key=lambda x:x["date"]):
        day=list(it)
        out.extend(predict_day(model,day,simulations,seed+len(out)))
        model.fit(day)
    return out

def residual_stats(rows, offsets=(0.0,0.0)):
    n=len(rows); eh=[]; ea=[]; em=[]; et=[]
    for r in rows:
        xh=r["actual_home"]-r["pred_home"]-offsets[0]
        xa=r["actual_away"]-r["pred_away"]-offsets[1]
        eh.append(xh); ea.append(xa); em.append(xh-xa); et.append(xh+xa)
    mae=(sum(abs(x) for x in eh+ea)/(2*n))
    return {"games":n,"home_bias_actual_minus_pred":sum(eh)/n,
            "away_bias_actual_minus_pred":sum(ea)/n,
            "total_bias_actual_minus_pred":sum(et)/n,
            "margin_bias_actual_minus_pred":sum(em)/n,
            "home_mae":sum(abs(x) for x in eh)/n,
            "away_mae":sum(abs(x) for x in ea)/n,
            "per_team_score_mae":mae,
            "total_mae":sum(abs(x) for x in et)/n,
            "margin_mae":sum(abs(x) for x in em)/n}

def nll(rows, offsets=(0.0,0.0)):
    vals=[]
    for r in rows:
        eh=r["actual_home"]-r["pred_home"]-offsets[0]
        ea=r["actual_away"]-r["pred_away"]-offsets[1]
        em,et=eh-ea,eh+ea
        for err,sd in ((em,r["margin_sd"]),(et,r["total_sd"])):
            sd=max(1e-6,sd)
            vals.append(.5*math.log(2*math.pi*sd*sd)+err*err/(2*sd*sd))
    return sum(vals)/len(vals)

def grouped_bootstrap(rows, offsets, reps=3000, seed=20261230):
    by=defaultdict(list)
    for r in rows: by[r["date"]].append(r)
    dates=sorted(by); rng=random.Random(seed); deltas=[]
    for _ in range(reps):
        sample=[r for _ in dates for r in by[rng.choice(dates)]]
        deltas.append(residual_stats(sample,offsets)["per_team_score_mae"]-
                      residual_stats(sample)["per_team_score_mae"])
    deltas.sort()
    return {"repetitions":reps,"mae_delta_candidate_minus_baseline":sum(deltas)/len(deltas),
            "ci95":[deltas[int(.025*len(deltas))],deltas[min(len(deltas)-1,int(.975*len(deltas)))]]}


def winner_probability_stats(rows, offsets=(0.0, 0.0)):
    losses, briers = [], []
    correct = 0
    for row in rows:
        margin_mean = (row["pred_home"] + offsets[0]) - (row["pred_away"] + offsets[1])
        p_home = 1.0 - (0.5 * (1.0 + math.erf(
            (0.0 - margin_mean) / (max(1e-6, row["margin_sd"]) * math.sqrt(2.0)))))
        actual = 1.0 if row["actual_home"] > row["actual_away"] else 0.0
        p = min(1.0 - 1e-12, max(1e-12, p_home))
        losses.append(-math.log(p if actual else 1.0-p))
        briers.append((p-actual)**2)
        correct += int((p >= 0.5) == bool(actual))
    n=len(rows)
    return {
        "games":n,
        "log_loss":sum(losses)/n,
        "brier":sum(briers)/n,
        "accuracy":correct/n,
    }


def grouped_metric_bootstrap(rows, offsets, metric, reps=3000, seed=20261231):
    by=defaultdict(list)
    for row in rows:
        by[row["date"]].append(row)
    dates=sorted(by)
    rng=random.Random(seed)
    deltas=[]
    for _ in range(reps):
        sample=[r for _ in dates for r in by[rng.choice(dates)]]
        base=winner_probability_stats(sample)[metric]
        adjusted=winner_probability_stats(sample,offsets)[metric]
        deltas.append(adjusted-base)
    deltas.sort()
    return {
        "repetitions":reps,
        "mean_delta_candidate_minus_baseline":sum(deltas)/len(deltas),
        "ci95":[deltas[int(.025*len(deltas))],deltas[min(len(deltas)-1,int(.975*len(deltas)))]],
    }

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--input",default="historical_archive/NBA/normalized/completed_games.csv.gz")
    ap.add_argument("--report",default="reports/backtest/NBA_SCORE_RESIDUAL_ROLLING.json")
    ap.add_argument("--simulations",type=int,default=1000)
    a=ap.parse_args()
    if a.simulations<1000: raise ValueError("at least 1000 Monte Carlo iterations required")
    rows=load_games(a.input)
    outer_idx=max(100,int(len(rows)*.70)); outer_date=rows[outer_idx]["date"]
    pre=[g for g in rows if g["date"]<outer_date]; test=[g for g in rows if g["date"]>=outer_date]
    cal_start=max(100,int(len(pre)*.80)); cal_date=pre[cal_start]["date"]
    fit=[g for g in pre if g["date"]<cal_date]
    cal=[g for g in pre if g["date"]>=cal_date]
    if len(fit)<1000 or len(cal)<500 or len(test)<1000: raise ValueError("insufficient chronological partitions")
    # Learn offsets only from the early calibration slice; select shrinkage on its later slice.
    split=max(100,int(len(cal)*.70)); offset_fit=cal[:split]; offset_select=cal[split:]
    m=NBAPregameModel().fit(fit)
    fit_res=walk(m,offset_fit,a.simulations,20261230)
    raw_h=sum(r["actual_home"]-r["pred_home"] for r in fit_res)/len(fit_res)
    raw_a=sum(r["actual_away"]-r["pred_away"] for r in fit_res)/len(fit_res)
    # walk() already updated the model with each offset-estimation date exactly once.
    select_res=walk(m,offset_select,a.simulations,20262230)
    candidates=[]
    selection_winner_baseline=winner_probability_stats(select_res)
    selection_residual_baseline=residual_stats(select_res)
    # Finer shrinkage resolution reduces coarse-grid selection error while all
    # candidates remain calibration-only and are judged again on the untouched holdout.
    for shrink in (0,.1,.2,.3,.4,.5,.6,.7,.8,.9,1.0):
        asymmetric=(raw_h*shrink,raw_a*shrink)
        common=((raw_h+raw_a)/2.0*shrink,)*2
        for kind,off in (("asymmetric",asymmetric),("common_score_shift",common)):
            score=residual_stats(select_res,off)
            winner=winner_probability_stats(select_res,off)
            candidates.append({
                "candidate_type":kind,"shrinkage":shrink,
                "offset_home":off[0],"offset_away":off[1],
                "score_mae":score["per_team_score_mae"],
                "total_mae":score["total_mae"],
                "margin_mae":score["margin_mae"],
                "joint_margin_total_nll":nll(select_res,off),
                "winner_log_loss":winner["log_loss"],
                "winner_brier":winner["brier"],
                "winner_metrics_not_worse_on_selection":(
                    winner["log_loss"]<=selection_winner_baseline["log_loss"] and
                    winner["brier"]<=selection_winner_baseline["brier"]
                ),
                "margin_mae_not_worse_on_selection":(
                    score["margin_mae"]<=selection_residual_baseline["margin_mae"]
                )
            })
    eligible=[x for x in candidates if
              x["winner_metrics_not_worse_on_selection"] and
              x["margin_mae_not_worse_on_selection"]]
    if not eligible:
        raise RuntimeError("no residual candidate preserves winner probability quality on calibration selection")
    selected=min(eligible,key=lambda x:(x["score_mae"],x["joint_margin_total_nll"]))
    offsets=(selected["offset_home"],selected["offset_away"])
    # Refit through all pre-test games. The final test remains untouched until now.
    final=NBAPregameModel().fit(pre)
    test_res=walk(final,test,a.simulations,20263230)
    baseline=residual_stats(test_res); adjusted=residual_stats(test_res,offsets)
    report={"sport":"NBA","status":"COMPLETED_ROLLING_SCORE_RESIDUAL_AUDIT",
      "method":"chronological date-grouped expanding walk-forward; same-day games forecast before updates; calibration-only static residual offsets; untouched final 30% holdout",
      "games_total":len(rows),"fit_games":len(fit),"offset_estimation_games":len(offset_fit),
      "calibration_selection_games":len(offset_select),"outer_holdout_games":len(test),
      "outer_holdout_dates":[test[0]["date"],test[-1]["date"]],
      "monte_carlo_iterations_per_game":a.simulations,
      "monte_carlo_games_verified":sum(r["mc_iterations"]==a.simulations for r in fit_res+select_res+test_res),
      "calibration_residual_offsets":{"home":raw_h,"away":raw_a},
      "candidate_grid":candidates,"selection_winner_baseline":selection_winner_baseline,
      "selection_residual_baseline":selection_residual_baseline,
      "winner_eligible_candidate_count":len(eligible),"selected_candidate":selected,
      "outer_holdout_baseline":baseline,"outer_holdout_adjusted":adjusted,
      "outer_holdout_joint_margin_total_nll":{"baseline":nll(test_res),"adjusted":nll(test_res,offsets),
        "delta_adjusted_minus_baseline":nll(test_res,offsets)-nll(test_res)},
      "outer_holdout_winner_probabilities":{
        "baseline":winner_probability_stats(test_res),
        "adjusted":winner_probability_stats(test_res,offsets),
        "paired_date_cluster_bootstrap":{
          "log_loss":grouped_metric_bootstrap(test_res,offsets,"log_loss",seed=20261231),
          "brier":grouped_metric_bootstrap(test_res,offsets,"brier",seed=20261232)
        }
      },
      "market_validation":{
        "status":"NOT_EVALUATED",
        "reason":"verified historical pregame spread and total lines are not joined to the NBA holdout games"
      },
      "paired_date_cluster_bootstrap":grouped_bootstrap(test_res,offsets),
      "rolling_90_day_windows":[],"promotion":"NOT_PROMOTED_PENDING_HOLDOUT_GATE"}
    # Chronological 90-day blocks expose drift instead of hiding it in an aggregate.
    bydate=defaultdict(list)
    for r in test_res: bydate[r["date"]].append(r)
    days=sorted(bydate)
    for start in range(0,len(days),90):
        block=[r for d in days[start:start+90] for r in bydate[d]]
        report["rolling_90_day_windows"].append({"date_range":[days[start],days[min(start+89,len(days)-1)]],
          "baseline":residual_stats(block),"adjusted":residual_stats(block,offsets)})
    ci=report["paired_date_cluster_bootstrap"]["ci95"]
    winner=report["outer_holdout_winner_probabilities"]
    winner_logloss_ok=winner["adjusted"]["log_loss"]<=winner["baseline"]["log_loss"]
    winner_brier_ok=winner["adjusted"]["brier"]<=winner["baseline"]["brier"]
    if (ci[1]<0 and adjusted["per_team_score_mae"]<baseline["per_team_score_mae"]
        and report["outer_holdout_joint_margin_total_nll"]["delta_adjusted_minus_baseline"]<0
        and winner_logloss_ok and winner_brier_ok):
        report["promotion"]="CANDIDATE_PASSES_SCORE_AND_WINNER_GATES_REQUIRES_MARKET_VALIDATION"
    Path(a.report).parent.mkdir(parents=True,exist_ok=True)
    Path(a.report).write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=="__main__": main()
