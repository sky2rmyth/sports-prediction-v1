"""CBA-only chronological calibration and market-benchmark backtest."""
from __future__ import annotations
import argparse, csv, gzip, json, math, pickle
from itertools import groupby
from pathlib import Path
from CBA.model import CBAPregameModel

def load_games(path):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError("CBA dataset is empty")
    required = ("date", "home_team", "away_team", "home_score", "away_score")
    for i, g in enumerate(rows, 2):
        if any(not g.get(k) for k in required):
            raise ValueError(f"row {i}: missing required field")
        g["home_score"] = float(g["home_score"])
        g["away_score"] = float(g["away_score"])
    rows.sort(key=lambda x: (x["date"], x["home_team"], x["away_team"]))
    return rows

def _actual(g):
    return 1 if g["home_score"] > g["away_score"] else 0

def _odds(v):
    try:
        x = float(str(v).strip().replace(",", "."))
        return x if 1.01 < x < 100 else None
    except (TypeError, ValueError):
        return None

def _logit(p):
    p = min(1-1e-8, max(1e-8, p))
    return math.log(p/(1-p))

def fit_platt(probabilities, outcomes):
    """Fit logistic calibration on pre-test chronological calibration predictions."""
    if len(probabilities) != len(outcomes) or len(probabilities) < 100:
        raise ValueError("at least 100 calibration predictions are required")
    if len(set(outcomes)) != 2:
        raise ValueError("calibration sample must contain both outcomes")
    xs = [_logit(p) for p in probabilities]
    slope, intercept = 1.0, 0.0
    # Damped Newton updates with a tiny ridge penalty for numerical stability.
    for _ in range(100):
        g0 = g1 = h00 = h01 = h11 = 0.0
        for x, y in zip(xs, outcomes):
            z = max(-35.0, min(35.0, intercept + slope*x))
            q = 1.0/(1.0+math.exp(-z))
            d = q-y
            w = max(1e-9, q*(1-q))
            g0 += d
            g1 += d*x
            h00 += w
            h01 += w*x
            h11 += w*x*x
        ridge = 1e-6
        h00 += ridge
        h11 += ridge
        det = h00*h11-h01*h01
        if det <= 1e-12:
            break
        di = (g0*h11-g1*h01)/det
        ds = (g1*h00-g0*h01)/det
        # Keep the transform monotone so it cannot reverse the model ranking.
        new_slope = max(0.01, min(5.0, slope-ds))
        new_intercept = max(-8.0, min(8.0, intercept-di))
        if abs(new_slope-slope)+abs(new_intercept-intercept) < 1e-8:
            slope, intercept = new_slope, new_intercept
            break
        slope, intercept = new_slope, new_intercept
    return {"method": "platt_logistic", "slope": slope, "intercept": intercept,
            "fit_games": len(probabilities)}

def _apply(p, calibration):
    z = calibration["intercept"] + calibration["slope"]*_logit(p)
    return 1.0/(1.0+math.exp(-max(-35.0, min(35.0, z))))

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

def _predict_period(model, rows, seed, calibrated=False):
    records=[]
    for date, it in groupby(rows, key=lambda x:x["date"]):
        day=list(it)
        updates=[]
        for g in day:
            pred=model.predict(str(g["home_team"]),str(g["away_team"]),
                               simulations=1000,seed=seed+len(records),
                               exact_probabilities=True)
            raw=float(pred["raw_probabilities"]["home_win"])
            p=float(pred["probabilities"]["home_win"]) if calibrated else raw
            ho,ao=_odds(g.get("home_odds_close")), _odds(g.get("away_odds_close"))
            market=None
            if ho is not None and ao is not None:
                market=(1.0/ho)/(1.0/ho+1.0/ao)
            records.append({"game":g,"raw":raw,"prob":p,"market":market,
                            "actual":_actual(g),"home_score_pred":pred["projected_home_score"],
                            "away_score_pred":pred["projected_away_score"]})
            updates.append(g)
        # Do not let any result from this date affect another same-date forecast.
        model.fit(updates)
    return records

def _subset_metrics(records, field):
    rs=[r for r in records if r[field] is not None]
    return _metrics([r[field] for r in rs],[r["actual"] for r in rs])

def run(input_path, report_path, model_path, warmup_fraction=.70,
        calibration_fraction=.20, seed=20261220):
    rows=load_games(input_path)
    warm_idx=max(100,int(len(rows)*warmup_fraction))
    if warm_idx>=len(rows)-50: raise ValueError("insufficient chronological holdout")
    test_date=rows[warm_idx]["date"]
    train=[g for g in rows if g["date"]<test_date]
    test=[g for g in rows if g["date"]>=test_date]
    # A separate, earlier chronological slice fits calibration; test is never touched.
    cal_idx=max(100,int(len(train)*(1-calibration_fraction)))
    cal_date=train[cal_idx]["date"]
    fit_rows=[g for g in train if g["date"]<cal_date]
    cal_rows=[g for g in train if g["date"]>=cal_date]
    if len(fit_rows)<100 or len(cal_rows)<100: raise ValueError("insufficient calibration split")

    cal_model=CBAPregameModel().fit(fit_rows)
    cal_predictions=_predict_period(cal_model,cal_rows,seed,calibrated=False)
    calibration=fit_platt([r["raw"] for r in cal_predictions],
                          [r["actual"] for r in cal_predictions])

    test_model=CBAPregameModel().fit(train)
    test_model.probability_calibration=calibration
    test_predictions=_predict_period(test_model,test,seed+100000,calibrated=True)

    outcomes=[r["actual"] for r in test_predictions]
    raw=[r["raw"] for r in test_predictions]
    calibrated=[_apply(p,calibration) for p in raw]
    market_records=[r for r in test_predictions if r["market"] is not None]
    market=[r["market"] for r in market_records]
    market_outcomes=[r["actual"] for r in market_records]
    prior=sum(_actual(g) for g in train)/len(train)
    prior_probs=[prior]*len(test_predictions)
    score_mae=sum(abs(r["home_score_pred"]-r["game"]["home_score"])
                  +abs(r["away_score_pred"]-r["game"]["away_score"])
                  for r in test_predictions)/(2*len(test_predictions))

    final_model=CBAPregameModel().fit(rows)
    final_model.probability_calibration=calibration
    Path(model_path).parent.mkdir(parents=True,exist_ok=True)
    with open(model_path,"wb") as f: pickle.dump(final_model,f,pickle.HIGHEST_PROTOCOL)
    report={
      "sport":"CBA",
      "validation":"date-grouped chronological holdout; calibration fit only on earlier pre-test predictions; same-date outcomes update only after all same-date forecasts",
      "total_completed_games":len(rows),
      "initial_training_games":len(train),
      "calibration_fit_games":len(fit_rows),
      "calibration_validation_games":len(cal_predictions),
      "out_of_sample_games":len(test_predictions),
      "training_date_range":[train[0]["date"],train[-1]["date"]],
      "calibration_date_range":[cal_rows[0]["date"],cal_rows[-1]["date"]],
      "test_date_range":[test[0]["date"],test[-1]["date"]],
      "probability_calibration":calibration,
      "out_of_sample_metrics":{
        "raw_model":_metrics(raw,outcomes),
        "calibrated_model":_metrics(calibrated,outcomes),
        "fixed_training_prior":_metrics(prior_probs,outcomes),
        "score_mae_per_team":score_mae
      },
      "market_matched_games":len(market_records),
      "market_comparison_on_matched_games":{
        "raw_model":_metrics([r["raw"] for r in market_records],market_outcomes),
        "calibrated_model":_metrics([_apply(r["raw"],calibration) for r in market_records],market_outcomes),
        "closing_odds_no_vig":_metrics(market,market_outcomes)
      },
      "closing_odds_coverage_in_test":len(market_records)/len(test_predictions),
      "market_note":"Only decimal closing 1X2 odds with both sides >1.01 and <100 are used; odds are normalized to remove overround. Spread and total markets remain unvalidated.",
      "final_model_games":final_model.trained_games,
      "final_model_path":model_path
    }
    Path(report_path).parent.mkdir(parents=True,exist_ok=True)
    Path(report_path).write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return report

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--input",default="historical_archive/CBA/normalized/completed_games.csv.gz")
    p.add_argument("--report",default="reports/backtest/CBA.json")
    p.add_argument("--model",default="artifacts/CBA/model.pkl")
    p.add_argument("--simulations",type=int,default=1000)
    p.add_argument("--warmup-fraction",type=float,default=.70)
    p.add_argument("--calibration-fraction",type=float,default=.20)
    a=p.parse_args()
    print(json.dumps(run(a.input,a.report,a.model,a.warmup_fraction,
                         a.calibration_fraction),ensure_ascii=False,indent=2))
if __name__=="__main__": main()
