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

def _normal_nll(error, sigma):
    """Gaussian marginal negative log likelihood for one forecast residual."""
    sigma = max(1e-6, float(sigma))
    return 0.5 * math.log(2.0 * math.pi * sigma * sigma) + (float(error) ** 2) / (2.0 * sigma * sigma)


def _select_score_parameters(fit_rows, calibration_rows, elo_factor):
    # Mean parameters are selected by score MAE; residual_alpha is selected by
    # pre-test margin/total marginal NLL because it changes uncertainty, not means.
    # No historical spread/total lines are available in this dataset, so this is
    # a distribution-quality proxy, NOT direct handicap/OU market validation.
    grid=[]
    for alpha in (0.10, 0.18, 0.26):
        for home_advantage in (1.6, 2.2, 2.8):
            for residual_alpha in (0.04, 0.08, 0.12):
                params={"elo_margin_factor":elo_factor,"ewma_alpha":alpha,
                        "home_advantage":home_advantage,"residual_alpha":residual_alpha}
                model=NBAPregameModel(**params).fit(fit_rows)
                score_errors=[]
                marginal_nll=[]
                for _, day_iter in groupby(calibration_rows,key=lambda x:x["date"]):
                    day=list(day_iter)
                    for g in day:
                        pred=model.predict(str(g["home_team"]),str(g["away_team"]),
                                           simulations=1000,exact_probabilities=True)
                        home_error=float(g["home_score"])-pred["projected_home_score"]
                        away_error=float(g["away_score"])-pred["projected_away_score"]
                        margin_error=home_error-away_error
                        total_error=home_error+away_error
                        uncertainty=pred["uncertainty"]
                        score_errors.extend((abs(home_error),abs(away_error)))
                        marginal_nll.extend((
                            _normal_nll(margin_error,uncertainty["margin_sd"]),
                            _normal_nll(total_error,uncertainty["total_sd"]),
                        ))
                    model.fit(day)
                mae=sum(score_errors)/len(score_errors)
                distribution_nll=sum(marginal_nll)/len(marginal_nll)
                grid.append({"parameters":params,"score_mae_per_team":mae,
                             "margin_total_marginal_nll":distribution_nll})
    best=min(grid,key=lambda x:(x["margin_total_marginal_nll"],x["score_mae_per_team"]))
    return best,grid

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
    score_selected,score_grid=_select_score_parameters(fit_rows,calibration_rows,selected["factor"])
    report=run_walk_forward(sport="NBA",model_class=NBAPregameModel,input_path=a.input,
        report_path=a.report,model_path=a.model,simulations=a.simulations,
        warmup_fraction=a.warmup_fraction,model_kwargs=score_selected["parameters"])
    report["inner_temporal_tuning"]={
        "method":"date-grouped pre-test calibration; Elo factor selected on an earlier period, outer 30% remains untouched",
        "fit_games":len(fit_rows),"calibration_games":len(calibration_rows),
        "selected_elo_factor":selected,"elo_candidate_count":len(grid),
        "selected_score_parameters":score_selected,"score_parameter_candidate_count":len(score_grid),
        "score_parameter_grid":score_grid,"elo_grid":grid
    }
    Path(a.report).write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=="__main__": main()
