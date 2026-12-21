"""Football-only nested chronological hyperparameter and probability calibration."""
from __future__ import annotations
import gzip, csv, math
from itertools import groupby, product
from pathlib import Path
from SHARED.walk_forward_eval import load_games
from FOOTBALL.model import FootballPregameModel

def _actual(g):
    return "home_win" if g["home_score"]>g["away_score"] else "away_win" if g["home_score"]<g["away_score"] else "draw"

def _loss(rows, temperature=1.0):
    total=0.0
    for probs,actual in rows:
        vals=[max(1e-12,probs[k]) for k in ("home_win","draw","away_win")]
        logits=[math.log(v)/temperature for v in vals]
        peak=max(logits); ex=[math.exp(v-peak) for v in logits]; z=sum(ex)
        calibrated={k:ex[i]/z for i,k in enumerate(("home_win","draw","away_win"))}
        total-=math.log(max(1e-12,calibrated[actual]))
    return total/len(rows)

def _evaluate(train, valid, params):
    model=FootballPregameModel(**params).fit(train)
    outputs=[]
    for _, day_iter in groupby(valid,key=lambda x:x["date"]):
        day=list(day_iter)
        updates=[]
        for g in day:
            pred=model.predict(str(g["home_team"]),str(g["away_team"]),simulations=1000,exact_only=True)
            outputs.append((pred["probabilities"],_actual(g)))
            updates.append(g)
        model.fit(updates)
    return outputs

def tune_parameters(path):
    rows=load_games(path)
    cutoff=max(100,int(len(rows)*0.56))
    cutoff_date=rows[cutoff]["date"]
    train=[g for g in rows if g["date"]<cutoff_date]
    valid=[g for g in rows if g["date"]>=cutoff_date and g["date"]<rows[int(len(rows)*0.70)]["date"]]
    if len(train)<1000 or len(valid)<500:
        raise ValueError("insufficient inner chronological tuning sample")
    candidates=[]
    for alpha,home_adv,rho in product((0.08,0.16,0.24),(0.04,0.08,0.12),(-0.03,-0.06,-0.09)):
        params={"ewma_alpha":alpha,"home_advantage_log":home_adv,"dc_rho":rho}
        outputs=_evaluate(train,valid,params)
        candidates.append((_loss(outputs),params,outputs))
    candidates.sort(key=lambda x:x[0])
    base_loss,params,outputs=candidates[0]
    temps=(0.75,0.85,0.95,1.0,1.05,1.15,1.25)
    calibrated=sorted((_loss(outputs,t),t) for t in temps)
    best_loss,best_temp=calibrated[0]
    params=dict(params); params["probability_temperature"]=best_temp
    return {
        "method":"inner chronological holdout; 27 parameter combinations; temperature calibration on same validation fold",
        "training_games":len(train),"validation_games":len(valid),
        "candidate_count":len(candidates),"best_uncalibrated_log_loss":base_loss,
        "best_calibrated_log_loss":best_loss,"temperature":best_temp,
        "parameters":params
    }
