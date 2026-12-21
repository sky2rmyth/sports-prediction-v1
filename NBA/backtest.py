"""NBA chronological validation with an independent early-period Elo calibration."""
from __future__ import annotations
import argparse, json, math
from itertools import groupby
from pathlib import Path
from NBA.model import NBAPregameModel
from SHARED.walk_forward_eval import load_games, run_walk_forward

ELO_FACTOR_GRID = [round(i * 0.001, 3) for i in range(0, 51)]

def _actual(g):
    return 1 if g["home_score"] > g["away_score"] else 0

def _predict_period(model, rows):
    out=[]
    for _, day_iter in groupby(rows, key=lambda x:x["date"]):
        day=list(day_iter)
        updates=[]
        for g in day:
            p=model.predict(str(g["home_team"]),str(g["away_team"]),
                            simulations=1000,exact_probabilities=True)["probabilities"]["home_win"]
            out.append((p,_actual(g)))
            updates.append(g)
        model.fit(updates)
    return out

def _metrics(rows):
    n=len(rows)
    eps=1e-15
    ll=-sum(y*math.log(max(eps,p))+(1-y)*math.log(max(eps,1-p)) for p,y in rows)/n
    brier=sum((p-y)**2 for p,y in rows)/n
    accuracy=sum((p>=0.5)==bool(y) for p,y in rows)/n
    return {"games":n,"log_loss":ll,"brier":brier,"accuracy":accuracy}

def _select_elo_factor(fit_rows, calibration_rows):
    grid=[]
    for factor in ELO_FACTOR_GRID:
        model=NBAPregameModel(elo_margin_factor=factor).fit(fit_rows)
        metrics=_metrics(_predict_period(model,calibration_rows))
        grid.append({"factor":factor,**metrics})
    return min(grid,key=lambda x:x["log_loss"]),grid

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--input",default="historical_archive/NBA/normalized/completed_games.csv.gz")
    p.add_argument("--report",default="reports/backtest/NBA.json")
    p.add_argument("--model",default="artifacts/NBA/model.pkl")
    p.add_argument("--simulations",type=int,default=1000)
    p.add_argument("--warmup-fraction",type=float,default=.70)
    p.add_argument("--calibration-fraction",type=float,default=.20)
    a=p.parse_args()
    rows=load_games(a.input)
    warm_idx=max(100,int(len(rows)*a.warmup_fraction))
    if warm_idx>=len(rows)-50: raise ValueError("insufficient chronological holdout")
    outer_date=rows[warm_idx]["date"]
    pretest=[g for g in rows if g["date"]<outer_date]
    cal_idx=max(100,int(len(pretest)*(1-a.calibration_fraction)))
    cal_date=pretest[cal_idx]["date"]
    fit_rows=[g for g in pretest if g["date"]<cal_date]
    calibration_rows=[g for g in pretest if g["date"]>=cal_date]
    if len(fit_rows)<1000 or len(calibration_rows)<500:
        raise ValueError("insufficient independent NBA Elo calibration period")
    selected,grid=_select_elo_factor(fit_rows,calibration_rows)
    report=run_walk_forward(sport="NBA",model_class=NBAPregameModel,input_path=a.input,
        report_path=a.report,model_path=a.model,simulations=a.simulations,
        warmup_fraction=a.warmup_fraction,model_kwargs={"elo_margin_factor":selected["factor"]})
    report["inner_temporal_tuning"]={
        "method":"date-grouped pre-test calibration; Elo factor selected on an earlier period, outer 30% remains untouched",
        "fit_games":len(fit_rows),"calibration_games":len(calibration_rows),
        "selected_elo_factor":selected,"candidate_count":len(grid),
        "grid":grid
    }
    Path(a.report).write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=="__main__": main()
