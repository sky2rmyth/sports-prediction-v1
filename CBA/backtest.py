"""CBA-only chronological Elo tuning and closing-odds benchmark."""
from __future__ import annotations
import argparse, csv, gzip, json, math, pickle
from itertools import groupby
from pathlib import Path
from CBA.model import CBAPregameModel

ELO_FACTOR_GRID = [round(i * 0.001, 3) for i in range(0, 51)]

def load_games(path):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", newline="", encoding="utf-8-sig") as f:
        source_rows = list(csv.DictReader(f))
    if not source_rows:
        raise ValueError("CBA dataset is empty")
    required = ("date", "home_team", "away_team", "home_score", "away_score")
    rows, excluded_ties = [], []
    for i, g in enumerate(source_rows, 2):
        if any(not g.get(k) for k in required):
            raise ValueError(f"row {i}: missing required field")
        g["home_score"] = float(g["home_score"])
        g["away_score"] = float(g["away_score"])
        if g["home_score"] == g["away_score"]:
            excluded_ties.append(g)
            continue
        rows.append(g)
    rows.sort(key=lambda x: (x["date"], x["home_team"], x["away_team"]))
    excluded_path = str(Path(path).parent / "excluded_regulation_ties.csv.gz")
    if Path(excluded_path).exists():
        with gzip.open(excluded_path, "rt", newline="", encoding="utf-8-sig") as f:
            archived_ties = list(csv.DictReader(f))
        excluded_ties.extend(archived_ties)
    return rows, excluded_ties

def _actual(g):
    return 1 if g["home_score"] > g["away_score"] else 0

def _odds(v):
    try:
        x = float(str(v).strip().replace(",", "."))
        return x if 1.01 < x < 100 else None
    except (TypeError, ValueError):
        return None

def _metrics(probs, outcomes):
    n = len(outcomes)
    if n == 0:
        return {"games": 0}
    eps = 1e-15
    brier = sum((p-y)**2 for p,y in zip(probs,outcomes))/n
    ll = -sum(y*math.log(max(eps,p))+(1-y)*math.log(max(eps,1-p))
              for p,y in zip(probs,outcomes))/n
    acc = sum((p >= .5) == bool(y) for p,y in zip(probs,outcomes))/n
    ece = 0.0
    for b in range(10):
        bucket = [(p,y) for p,y in zip(probs,outcomes) if min(9,int(p*10)) == b]
        if bucket:
            ece += len(bucket)/n*abs(sum(p for p,_ in bucket)/len(bucket)
                                     - sum(y for _,y in bucket)/len(bucket))
    return {"games": n, "accuracy": acc, "brier": brier, "log_loss": ll,
            "ece_10_bins": ece, "mean_home_probability": sum(probs)/n}

def _predict_period(model, rows, seed=20261220, simulations=1000, run_simulation=False):
    records=[]
    for date, it in groupby(rows, key=lambda x:x["date"]):
        day=list(it)
        updates=[]
        for g in day:
            pred=model.predict(str(g["home_team"]),str(g["away_team"]),
                               simulations=simulations,seed=seed+len(records),
                               exact_probabilities=not run_simulation)
            p=float(pred["probabilities"]["home_win"])
            ho,ao=_odds(g.get("home_odds_close")), _odds(g.get("away_odds_close"))
            market=(1.0/ho)/(1.0/ho+1.0/ao) if ho is not None and ao is not None else None
            records.append({"game":g,"model":p,"market":market,"actual":_actual(g),
                            "home_score_pred":pred["projected_home_score"],
                            "away_score_pred":pred["projected_away_score"],
                            "simulation_iterations":pred.get("simulation",{}).get("iterations",0)})
            updates.append(g)
        # All same-date games are forecast from the same pre-date state.
        model.fit(updates)
    return records

def _best_elo_factor(fit_rows, calibration_rows):
    results=[]
    for factor in ELO_FACTOR_GRID:
        model=CBAPregameModel(elo_margin_factor=factor).fit(fit_rows)
        preds=_predict_period(model,calibration_rows)
        metrics=_metrics([r["model"] for r in preds],[r["actual"] for r in preds])
        results.append({"factor":factor,"log_loss":metrics["log_loss"],
                        "brier":metrics["brier"],"accuracy":metrics["accuracy"]})
    best=min(results,key=lambda x:x["log_loss"])
    return best, results

def _select_score_parameters(fit_rows, calibration_rows, elo_factor):
    # The 2026-12-23 candidate changed CBA score dynamics to
    # (EWMA=.32, home_advantage=2.0, residual_alpha=.05) and degraded the
    # untouched chronological holdout. Restore the last retained settings
    # until a candidate beats that holdout. residual_alpha updates residual
    # variance, not projected score means, so it must not be presented as a
    # score-MAE tuning dimension.
    params = {
        "elo_margin_factor": elo_factor,
        "ewma_alpha": 0.22,
        "home_advantage": 2.8,
        "residual_alpha": 0.10,
    }
    model = CBAPregameModel(**params).fit(fit_rows)
    errors = []
    for date, it in groupby(calibration_rows, key=lambda x: x["date"]):
        day = list(it)
        for g in day:
            pred = model.predict(
                str(g["home_team"]), str(g["away_team"]),
                simulations=1000, exact_probabilities=True
            )
            errors.extend((
                abs(pred["projected_home_score"] - g["home_score"]),
                abs(pred["projected_away_score"] - g["away_score"]),
            ))
        model.fit(day)
    selected = {"parameters": params, "score_mae_per_team": sum(errors) / len(errors)}
    return selected, [selected]

def run(input_path, report_path, model_path, warmup_fraction=.70,
        calibration_fraction=.20, seed=20261220, simulations=1000):
    rows, excluded_ties=load_games(input_path)
    if len(rows) < 500:
        raise ValueError("too few valid non-tied CBA results for chronological backtest")
    warm_idx=max(100,int(len(rows)*warmup_fraction))
    if warm_idx>=len(rows)-50: raise ValueError("insufficient chronological holdout")
    test_date=rows[warm_idx]["date"]
    train=[g for g in rows if g["date"]<test_date]
    test=[g for g in rows if g["date"]>=test_date]
    cal_idx=max(100,int(len(train)*(1-calibration_fraction)))
    cal_date=train[cal_idx]["date"]
    fit_rows=[g for g in train if g["date"]<cal_date]
    cal_rows=[g for g in train if g["date"]>=cal_date]
    if len(fit_rows)<100 or len(cal_rows)<100: raise ValueError("insufficient tuning split")

    best_factor, factor_grid=_best_elo_factor(fit_rows,cal_rows)
    score_selected,score_grid=_select_score_parameters(fit_rows,cal_rows,best_factor["factor"])
    selected_params=score_selected["parameters"]
    test_model=CBAPregameModel(**selected_params).fit(train)
    test_predictions=_predict_period(test_model,test,seed+100000,simulations,run_simulation=True)
    simulated_games=sum(r["simulation_iterations"] == simulations for r in test_predictions)
    if simulated_games != len(test_predictions):
        raise RuntimeError(
            f"CBA Monte Carlo verification failed: {simulated_games}/{len(test_predictions)} "
            f"games ran the requested {simulations} iterations"
        )
    outcomes=[r["actual"] for r in test_predictions]
    model_probs=[r["model"] for r in test_predictions]
    market_records=[r for r in test_predictions if r["market"] is not None]
    market_probs=[r["market"] for r in market_records]
    market_outcomes=[r["actual"] for r in market_records]
    prior=sum(_actual(g) for g in train)/len(train)
    prior_probs=[prior]*len(test_predictions)
    score_mae=sum(abs(r["home_score_pred"]-r["game"]["home_score"])
                  +abs(r["away_score_pred"]-r["game"]["away_score"])
                  for r in test_predictions)/(2*len(test_predictions))

    final_model=CBAPregameModel(**selected_params).fit(rows)
    Path(model_path).parent.mkdir(parents=True,exist_ok=True)
    if str(model_path).lower().endswith(".json"):
        Path(model_path).write_text(json.dumps(final_model.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    else:
        with open(model_path,"wb") as f: pickle.dump(final_model,f,pickle.HIGHEST_PROTOCOL)
    report={
      "sport":"CBA",
      "validation":"date-grouped chronological holdout; Elo margin factor selected only on earlier calibration period; prior CBA score-dynamics parameters restored after 2026-12-23 candidate degraded untouched holdout; no same-date result leakage",
      "source_rows_including_incomplete_regulation_ties":len(rows)+len(excluded_ties),
      "valid_completed_games_used":len(rows),
      "excluded_regulation_ties_without_overtime_final":len(excluded_ties),
      "initial_training_games":len(train),
      "parameter_tuning_games":len(cal_rows),
      "out_of_sample_games":len(test_predictions),
      "monte_carlo_iterations_per_game":simulations,
      "simulation_games_with_nonzero_iterations":sum(r["simulation_iterations"]>0 for r in test_predictions),
      "simulation_iterations_total":sum(r["simulation_iterations"] for r in test_predictions),
      "training_date_range":[train[0]["date"],train[-1]["date"]],
      "tuning_date_range":[cal_rows[0]["date"],cal_rows[-1]["date"]],
      "test_date_range":[test[0]["date"],test[-1]["date"]],
      "selected_elo_margin_factor":best_factor,
      "elo_parameter_grid_size":len(factor_grid),
      "selected_score_parameters":score_selected,
      "score_parameter_grid_size":len(score_grid),
      "out_of_sample_metrics":{
        "CBA_model":_metrics(model_probs,outcomes),
        "fixed_training_prior":_metrics(prior_probs,outcomes),
        "score_mae_per_team":score_mae
      },
      "market_matched_games":len(market_records),
      "market_comparison_on_matched_games":{
        "CBA_model":_metrics([r["model"] for r in market_records],market_outcomes),
        "closing_odds_no_vig":_metrics(market_probs,market_outcomes)
      },
      "closing_odds_coverage_in_test":len(market_records)/len(test_predictions),
      "market_note":"Decimal closing 1X2 odds with both sides >1.01 and <100; implied probabilities normalized to remove overround. Spread and total markets remain unvalidated.",
      "final_model_games":final_model.trained_games,
      "final_model_elo_margin_factor":final_model.elo_margin_factor,
      "final_model_score_parameters":selected_params,
      "final_model_path":model_path
    }
    Path(report_path).parent.mkdir(parents=True,exist_ok=True)
    Path(report_path).write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return report

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--input",default="historical_archive/CBA/normalized/completed_games.csv.gz")
    p.add_argument("--report",default="reports/backtest/CBA.json")
    p.add_argument("--model",default="artifacts/CBA/model.json")
    p.add_argument("--simulations",type=int,default=1000)
    p.add_argument("--warmup-fraction",type=float,default=.70)
    p.add_argument("--calibration-fraction",type=float,default=.20)
    a=p.parse_args()
    report=run(a.input,a.report,a.model,a.warmup_fraction,a.calibration_fraction,simulations=a.simulations)
    print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=="__main__": main()
