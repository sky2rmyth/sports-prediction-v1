"""NBA chronological walk-forward training and validation entrypoint."""
from __future__ import annotations
import argparse, json
from NBA.model import NBAPregameModel
from SHARED.walk_forward_eval import run_walk_forward

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--input",default="historical_archive/NBA/normalized/completed_games.csv.gz")
    p.add_argument("--report",default="reports/backtest/NBA.json")
    p.add_argument("--model",default="artifacts/NBA/model.pkl")
    p.add_argument("--simulations",type=int,default=1000)
    a=p.parse_args()
    print(json.dumps(run_walk_forward(sport="NBA",model_class=NBAPregameModel,input_path=a.input,report_path=a.report,model_path=a.model,simulations=a.simulations),ensure_ascii=False,indent=2))
if __name__=="__main__": main()
