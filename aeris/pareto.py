"""Empirical Pareto fronts and held-out-scenario policy selection.

This is selection among already implemented policies, not continuous trajectory
optimization. All results are retrospective on six previously studied SUMO
demand realizations and modeled resource costs.
"""
import argparse,csv,json,math,statistics
from pathlib import Path
from .evidence import resource_evidence,unique,effects

POLICIES=("adaptive_voi","cooperative_voi","independent_voi","cooperative_entropy","prior_only")
OBJECTIVES=("loss","energy_j","uncovered","attempted")
PROFILES={"decision_first":(1.,0.,0.,0.),"balanced":(1.,.10,.10,.05),"resource_first":(1.,.30,.10,.15)}

def dominates(a,b):
    if len(a)!=len(b) or not a or any(not math.isfinite(x) for x in (*a,*b)):raise ValueError("Invalid objectives")
    return all(x<=y for x,y in zip(a,b)) and any(x<y for x,y in zip(a,b))

def frontier(vectors):
    return sorted(p for p,v in vectors.items() if not any(dominates(w,v) for q,w in vectors.items() if p!=q))

def vector(m):
    return (m["loss"],m["energy_j"],1-m["coverage"],m["attempted"])

def utility(m,energy,packets,weights):
    # Fixed denominators, independent of observed performance or held-out labels.
    v=vector(m);normalized=(v[0],v[1]/(2*energy),v[2],v[3]/(56*packets))
    return sum(a*b for a,b in zip(weights,normalized))

def analyze(root,traffic_hash):
    audited=resource_evidence(root,traffic_hash,True)
    path=unique(root,"metrics.csv")
    metrics=("loss","energy_j","coverage","attempted","delivered","duplicate_attempts","travel_m","brier")
    rows={}
    with path.open(newline="") as f:
        for r in csv.DictReader(f):
            key=(int(r["scenario"]),int(float(r["energy_budget_j"])),int(r["packet_cap"]),int(r["seed"]),r["policy"])
            rows[key]={m:float(r[m]) for m in metrics}
    def mean(seq):
        return {m:statistics.mean(r[m] for r in seq) for m in metrics}
    conditions={}
    for e in (64000,70000):
        for c in (2,6):
            scenario={i:{p:mean([rows[i,e,c,s,p] for s in range(7000,7003)]) for p in POLICIES} for i in range(6)}
            overall={p:mean([scenario[i][p] for i in scenario]) for p in POLICIES}
            front=frontier({p:vector(v) for p,v in overall.items()})
            profiles={}
            for name,w in PROFILES.items():
                folds=[]
                for held in scenario:
                    training={p:mean([scenario[i][p] for i in scenario if i!=held]) for p in POLICIES}
                    eligible=frontier({p:vector(v) for p,v in training.items()})
                    choice=min(eligible,key=lambda p:(utility(training[p],e,c,w),p))
                    folds.append({"held_scenario":held,"selected":choice,"training_front":eligible,"held_metrics":scenario[held][choice]})
                result=mean([f["held_metrics"] for f in folds])
                comparisons={p:effects([utility(f["held_metrics"],e,c,w)-utility(scenario[f["held_scenario"]][p],e,c,w) for f in folds]) for p in POLICIES}
                profiles[name]={"weights":w,"selections":{p:sum(f["selected"]==p for f in folds) for p in POLICIES},"held_metrics":result,"held_score":utility(result,e,c,w),"fixed_policy_scores":{p:utility(v,e,c,w) for p,v in overall.items()},"paired_score_difference":comparisons,"folds":folds}
            conditions[f"{e}:{c}"]={"mean_metrics":overall,"empirical_front":front,"profiles":profiles}
    return {"origin":"retrospective analysis of simulation artifacts","source_csv_sha256":audited["csv_sha256"],"source_summary_sha256":audited["sha256"],"runs_analyzed":audited["metrics"]["runs"],"objectives_minimized":OBJECTIVES,"conditions":conditions,"limitations":"Empirical nondominance of mean outcomes among five existing policies only, not global Pareto optimality. Four resource configurations analyzed separately. Profiles are illustrative analyst-chosen weights, not calibrated costs. Leave-one-scenario-out selection excludes the held scenario from ranking, but all six scenarios were previously used in development. Three sensor seeds averaged within each scenario, no independent field or geographical validation, no new SUMO runs. Prior-only is explicitly included as a zero-resource baseline."}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--adaptive",type=Path,required=True);p.add_argument("--traffic-hash",required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    result=analyze(a.adaptive,a.traffic_hash)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open("x") as f:json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps({k:{"front":v["empirical_front"],"profiles":{n:{"selections":p["selections"],"held_score":p["held_score"],"fixed_policy_scores":p["fixed_policy_scores"]} for n,p in v["profiles"].items()}} for k,v in result["conditions"].items()},indent=2))
