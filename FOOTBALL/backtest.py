"""Football chronological walk-forward validation with inner temporal tuning."""
from __future__ import annotations
import argparse, json
from FOOTBALL.model import FootballPregameModel
from FOOTBALL.tune import tune_parameters
from SHARED.walk_forward_eval import run_walk_forward

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--input",default="historical_archive/FOOTBALL/normalized/completed_matches.csv.gz")
    p.add_argument("--report",default="reports/backtest/FOOTBALL.json")
    p.add_argument("--model",default="artifacts/FOOTBALL/model.pkl")
    p.add_argument("--simulations",type=int,default=1000)
    a=p.parse_args()
    selected=tune_parameters(a.input)
    report=run_walk_forward(sport="FOOTBALL",model_class=FootballPregameModel,
        input_path=a.input,report_path=a.report,model_path=a.model,
        simulations=a.simulations,model_kwargs=selected["parameters"])
    report["inner_temporal_tuning"]=selected
    from pathlib import Path
    Path(a.report).write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\\n",encoding="utf-8")
    print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=="__main__": main()
