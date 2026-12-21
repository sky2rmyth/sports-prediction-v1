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
    # Three strictly ordered periods: fit candidate parameters, choose a
    # calibration temperature, then leave the final 30% untouched for the
    # outer walk-forward evaluation. No sample selects parameters and temperature.
    n=len(rows)
    tune_cut=max(100,int(n*0.56))
    calibration_cut=max(tune_cut+100,int(n*0.63))
    outer_cut=max(calibration_cut+100,int(n*0.70))
    tune_date=rows[tune_cut]["date"]
    calibration_date=rows[calibration_cut]["date"]
    outer_date=rows[outer_cut]["date"]
    train=[g for g in rows if g["date"]<tune_date]
    tune=[g for g in rows if tune_date<=g["date"]<calibration_date]
    calibration=[g for g in rows if calibration_date<=g["date"]<outer_date]
    if len(train)<1000 or len(tune)<500 or len(calibration)<500:
        raise ValueError("insufficient independent chronological tuning/calibration samples")
    candidates=[]
    for alpha,home_adv,rho in product((0.08,0.16,0.24),(0.04,0.08,0.12),(-0.03,-0.06,-0.09)):
        params={"ewma_alpha":alpha,"home_advantage_log":home_adv,"dc_rho":rho}
        outputs=_evaluate(train,tune,params)
        candidates.append((_loss(outputs),params))
    candidates.sort(key=lambda x:x[0])
    tune_loss,params=candidates[0]
    # Calibrate only on a later block never used to choose alpha/home advantage/DC rho.
    calibration_outputs=_evaluate(train+tune,calibration,params)
    temps=(0.70,0.80,0.90,0.95,1.0,1.05,1.10,1.20,1.30)
    calibrated=sorted((_loss(calibration_outputs,t),t) for t in temps)
    best_loss,best_temp=calibrated[0]
    uncalibrated_loss=_loss(calibration_outputs,1.0)
    params=dict(params); params["probability_temperature"]=best_temp
    return {
        "method":"nested chronological tuning: 56% fit, 7% parameter selection, 7% independent temperature calibration, final 30% reserved for outer walk-forward",
        "training_games":len(train),"parameter_selection_games":len(tune),
        "calibration_games":len(calibration),
        "candidate_count":len(candidates),"best_parameter_selection_log_loss":tune_loss,
        "calibration_log_loss_before":uncalibrated_loss,
        "calibration_log_loss_after":best_loss,"temperature":best_temp,
        "parameters":params
    }

