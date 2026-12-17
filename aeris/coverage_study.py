"""Exploratory coverage/uncertainty tradeoff study on archived SUMO traffic.

Earlier and later windows are disjoint, but both were used in previous research.
This is not independent external validation.
"""
import argparse,csv,json,statistics,random
from pathlib import Path
from .active_traffic import snapshots
from .dynamic_perception import simulate

WEIGHTS=(0.,.1,.3,1.,3.,10.)
METRICS=("mean_brier","mean_entropy_bits","coverage","travel_m","observations")
def aggregate(rows):
    return {k:{"mean":statistics.mean(r[k] for r in rows),"sample_sd":statistics.stdev(r[k] for r in rows) if len(rows)>1 else None} for k in METRICS}

def select_weight(calibration,minimum=.5):
    """Choose lowest Brier among feasible weights; otherwise greatest coverage."""
    eligible=[w for w,s in calibration.items() if s["coverage"]["mean"]>=minimum]
    if eligible:return min(eligible,key=lambda w:(calibration[w]["mean_brier"]["mean"],w)),True
    return min(calibration,key=lambda w:(-calibration[w]["coverage"]["mean"],calibration[w]["mean_brier"]["mean"],w)),False

def run(root,out,seeds=10):
    if not 2<=seeds<=100:raise ValueError("Invalid seed count")
    times=list(range(300,900,20));points,states,checksum=snapshots(root,times,25)
    train={t:states[t] for t in times if t<600};test={t:states[t] for t in times if t>=600}
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    rows=[]
    def evaluate(split,subset,policy,weight,seed_range):
        group=[]
        for seed in seed_range:
            m,_=simulate(points,subset,seed,policy,coverage_weight=weight)
            group.append(m);rows.append(dict(split=split,coverage_weight=weight,**m))
        return aggregate(group)
    calibration={w:evaluate("calibration",train,"coverage_active",w,range(seeds)) for w in WEIGHTS}
    selected,feasible=select_weight(calibration)
    evaluation={p:evaluate("evaluation",test,p,selected,range(1000,1000+seeds)) for p in ("active","nearest","fixed","coverage_active")}
    with (out/"metrics.csv").open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    result={"origin":"simulation","source_fcd_sha256":checksum,"calibration_times_s":list(train),"evaluation_times_s":list(test),"calibration_seed_count":seeds,"evaluation_seed_count":seeds,"selected_coverage_weight":selected,"calibration_target_coverage":.5,"calibration_target_met":feasible,"calibration":calibration,"evaluation":evaluation,"runs":len(rows),"limitations":"Exploratory temporal split within an already studied SUMO scenario; no independent external validation. Hypothetical sensor and movement model. No real hazard labels. Each window starts at the same centroid with 700 m per UAV, max 60 m per epoch, two UAVs and 100 m view radius. Coverage means any observation, not reliable detection."}
    (out/"summary.json").write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--traffic",required=True,type=Path);p.add_argument("--out",required=True,type=Path);p.add_argument("--seeds",type=int,default=10)
    a=p.parse_args();run(a.traffic,a.out,a.seeds)
