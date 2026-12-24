"""Fit research-only market calibrators from verified pregame review samples.

Unlike production calibration, this diagnostic intentionally includes samples that
have not passed the production eligibility gate. It never overwrites the live
calibration artifact and reports in-sample metrics explicitly.
"""
from __future__ import annotations
import json, math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
OUT = ROOT / "artifacts" / "research_market_calibration_2026-12-24.json"
MARKETS = ("handicap", "total")
CANDIDATES = [round(0.80 + i * 0.01, 2) for i in range(41)]

def clamp(p):
    return min(1 - 1e-6, max(1e-6, float(p)))

def transform(p, t):
    p = clamp(p)
    z = math.log(p / (1-p)) / t
    return 1 / (1 + math.exp(-max(-30, min(30, z))))

def brier(rows, t=1.0):
    return sum((transform(p,t)-y)**2 for p,y,_ in rows) / len(rows) if rows else None

def logloss(rows, t=1.0):
    if not rows: return None
    total = 0.0
    for p,y,_ in rows:
        q = clamp(transform(p,t))
        total -= y*math.log(q)+(1-y)*math.log(1-q)
    return total/len(rows)

def fit_binary(rows):
    if not rows:
        return {"samples":0,"temperature":1.0,"status":"NO_RESEARCH_SAMPLES"}
    best=(float("inf"),1.0)
    for t in CANDIDATES:
        # Same regularized objective as production; diagnostic only.
        loss=logloss(rows,t)+0.08*(math.log(t)**2)/(0.20**2)
        if loss < best[0]: best=(loss,t)
    return {
        "samples":len(rows),"temperature":best[1],
        "status":"RESEARCH_ONLY_IN_SAMPLE_FIT",
        "baseline_brier":round(brier(rows),6),
        "fitted_brier":round(brier(rows,best[1]),6),
        "baseline_log_loss":round(logloss(rows),6),
        "fitted_log_loss":round(logloss(rows,best[1]),6),
        "fit_objective":round(best[0],6),
        "canonical_ids":[x[2] for x in rows],
    }

def softmax_temp(vec,t):
    logits={k:math.log(clamp(v))/t for k,v in vec.items()}
    peak=max(logits.values())
    ex={k:math.exp(v-peak) for k,v in logits.items()}
    den=sum(ex.values())
    return {k:v/den for k,v in ex.items()}

def fit_football_1x2(rows):
    if not rows:
        return {"samples":0,"temperature":1.0,"status":"NO_RESEARCH_SAMPLES"}
    def loss(t):
        total=0
        for vec,target,cid in rows:
            p=clamp(softmax_temp(vec,t)[target])
            total-=math.log(p)
        return total/len(rows)+0.08*(math.log(t)**2)/(0.20**2)
    t=min(CANDIDATES,key=loss)
    def ll(temp):
        return -sum(math.log(clamp(softmax_temp(v,temp)[y])) for v,y,_ in rows)/len(rows)
    def br(temp):
        z=0
        for v,y,_ in rows:
            q=softmax_temp(v,temp)
            z+=sum((q[k]-(1 if k==y else 0))**2 for k in ("home_win","draw","away_win"))
        return z/len(rows)
    return {"samples":len(rows),"temperature":t,"status":"RESEARCH_ONLY_IN_SAMPLE_FIT",
            "baseline_brier":round(br(1.0),6),"fitted_brier":round(br(t),6),
            "baseline_log_loss":round(ll(1.0),6),"fitted_log_loss":round(ll(t),6),
            "fit_objective":round(loss(t),6),"canonical_ids":[x[2] for x in rows]}

def main():
    latest={}
    sources=[]
    for path in sorted(REPORTS.glob("review_samples_*.json")):
        payload=json.loads(path.read_text(encoding="utf-8"))
        sources.append(path.name)
        for sample in payload.get("samples",[]):
            cid=sample.get("canonical_id")
            if cid: latest[cid]=sample
    binary={(s,m):[] for s in ("NBA","CBA","FOOTBALL") for m in MARKETS}
    winners={(s):[] for s in ("NBA","CBA")}
    football_1x2=[]
    included=set()
    excluded={"not_pregame_verified":0,"missing_line_or_probability_or_settlement":0}
    for cid,s in latest.items():
        if s.get("pregame_verified") is not True:
            excluded["not_pregame_verified"]+=1
            continue
        sport=s.get("sport")
        if sport not in ("NBA","CBA","FOOTBALL"): continue
        pred=s.get("prediction",{})
        lines=s.get("market_lines",{})
        settlement=s.get("settlement",{})
        any_added=False
        if sport in ("NBA","CBA") and pred.get("winner_probability") is not None and pred.get("winner") in ("HOME","AWAY"):
            actual=s.get("actual",{}).get("winner")
            if actual in ("HOME","AWAY"):
                winners[sport].append((float(pred["winner_probability"]),float(pred["winner"]==actual),cid))
                any_added=True
        if sport=="FOOTBALL":
            vec=pred.get("probabilities") or {}
            actual=s.get("actual",{}).get("winner")
            target={"HOME":"home_win","DRAW":"draw","AWAY":"away_win","HOME_WIN":"home_win","AWAY_WIN":"away_win"}.get(actual)
            if target and all(k in vec for k in ("home_win","draw","away_win")):
                football_1x2.append(({k:float(vec[k]) for k in ("home_win","draw","away_win")},target,cid))
                any_added=True
        for market,pkey,rkey in (("handicap","handicap_probability","handicap_result"),("total","total_probability","total_result")):
            p=pred.get(pkey); result=settlement.get(rkey); line=lines.get(market)
            if p is None or line is None or result not in ("full_win","half_win","full_loss","half_loss"):
                continue
            binary[(sport,market)].append((float(p),1.0 if result in ("full_win","half_win") else 0.0,cid))
            any_added=True
        if any_added: included.add(cid)
    result={"schema_version":1,"status":"RESEARCH_ONLY_NOT_FOR_LIVE_PRODUCTION",
            "generated_from":"pregame_verified canonical review samples; production eligibility gate deliberately bypassed for exploratory fitting",
            "source_reports":sources,"unique_review_fixtures":len(latest),
            "fixtures_with_research_targets":len(included),"excluded_counts":excluded,
            "markets":{s:{m:fit_binary(binary[(s,m)]) for m in MARKETS} for s in ("NBA","CBA","FOOTBALL")},
            "winner":{s:fit_binary(winners[s]) for s in ("NBA","CBA")},
            "football_1x2":fit_football_1x2(football_1x2),
            "guardrails":{"in_sample_metrics_only":True,"not_out_of_sample_validation":True,
                          "does_not_modify_artifacts_market_calibration_json":True,
                          "must_not_be_used_for_production_until_independently_validated":True}}
    OUT.parent.mkdir(parents=True,exist_ok=True)
    OUT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"output":str(OUT),"fixtures":len(latest),"research_targets":len(included),
                      "markets":result["markets"],"winner":result["winner"],
                      "football_1x2":result["football_1x2"]},ensure_ascii=False,indent=2))
if __name__=="__main__": main()
