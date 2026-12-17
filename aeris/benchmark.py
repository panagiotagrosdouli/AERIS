"""Offline multi-UAV inspection experiment on imported roads and external ground truth.

Only the sensor observations and decisions are simulated. No write to the field DB.
"""
import argparse
import csv
import hashlib
import json
import math
import random
import sqlite3
import statistics
from pathlib import Path
from .core import distance_m, entropy, information_gain, update

def sha(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""): h.update(chunk)
    return h.hexdigest()

def load_inputs(database, labels):
    with sqlite3.connect(Path(database).resolve().as_uri()+"?mode=ro",uri=True) as c:
        rows=c.execute("SELECT id,lat1,lon1,lat2,lon2 FROM roads ORDER BY id").fetchall()
    geometry={r[0]:((r[1]+r[3])/2,(r[2]+r[4])/2) for r in rows}
    truth={}
    sources=set()
    with Path(labels).open(newline="",encoding="utf-8-sig") as f:
        reader=csv.DictReader(f)
        if not {"road_id","hazard","source"} <= set(reader.fieldnames or []):
            raise ValueError("CSV must contain road_id,hazard,source")
        for r in reader:
            k=r["road_id"]
            if k not in geometry or k in truth or r["hazard"] not in ("0","1") or not r["source"].strip():
                raise ValueError("Invalid/duplicate ground truth row: "+k)
            truth[k]=int(r["hazard"])
            sources.add(r["source"].strip())
    if not truth: raise ValueError("No verified ground truth supplied")
    if len(set(truth.values()))<2: raise ValueError("Ground truth must contain positive and negative roads")
    return {k:geometry[k] for k in sorted(truth)},truth,sorted(sources)

def simulate(roads,truth,start,seed,policy,uavs,steps,budget,sensitivity,specificity,weight):
    if policy not in ("active","nearest","fixed"): raise ValueError("Invalid policy")
    if set(roads)!=set(truth) or not roads: raise ValueError("Road/truth mismatch")
    if not (uavs>0 and steps>0 and budget>0 and .5<sensitivity<1 and .5<specificity<1 and weight>=0):
        raise ValueError("Invalid experiment parameters")
    ids=sorted(roads)
    p={k:.5 for k in ids}
    visits={k:0 for k in ids}
    pos=[start]*uavs
    spent=[0.0]*uavs
    trace=[]
    # Shared posterior, centralized sequential dispatch, equal budgets per vehicle.
    for step in range(steps):
        for u in range(uavs):
            candidates=[]
            for k in ids:
                d=distance_m(pos[u],roads[k])
                if spent[u]+d>budget+1e-8: continue
                ig=information_gain(p[k],sensitivity,specificity)
                score=ig-weight*d/budget
                # Fixed and nearest inspect unvisited roads first; stable tie-breaking.
                key=(-score,d,k) if policy=="active" else ((visits[k]>0,d,k) if policy=="nearest" else (visits[k]>0,k))
                candidates.append((key,k,d,ig))
            if not candidates: continue
            _,k,d,ig=min(candidates)
            # Common random numbers by road/visit, independent of policy order.
            rng=random.Random(f"{seed}:{k}:{visits[k]}")
            positive=rng.random()<(sensitivity if truth[k] else 1-specificity)
            before=p[k]
            p[k]=update(before,positive,sensitivity,specificity)
            visits[k]+=1
            spent[u]+=d
            pos[u]=roads[k]
            trace.append(dict(step=step,uav=u,road_id=k,lat=pos[u][0],lon=pos[u][1],travel_m=d,positive=int(positive),prior=before,posterior=p[k],expected_gain_bits=ig))
    tp=sum(p[k]>=.5 and truth[k] for k in ids)
    # Unvisited roads are unknown and counted as abstentions, not predictions.
    observed=[k for k in ids if visits[k]]
    tp=sum(p[k]>=.5 and truth[k] for k in observed)
    fp=sum(p[k]>=.5 and not truth[k] for k in observed)
    fn=sum((not visits[k] or p[k]<.5) and truth[k] for k in ids)
    return dict(seed=seed,policy=policy,observations=len(trace),coverage=len(observed)/len(ids),entropy_bits=sum(entropy(x) for x in p.values()),brier=statistics.mean((p[k]-truth[k])**2 for k in ids),f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.0,travel_m=sum(spent)),trace

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--db",required=True,type=Path)
    a.add_argument("--labels",required=True,type=Path)
    a.add_argument("--out",required=True,type=Path)
    a.add_argument("--start",required=True,nargs=2,type=float,metavar=("LAT","LON"))
    a.add_argument("--sensitivity",required=True,type=float)
    a.add_argument("--specificity",required=True,type=float)
    a.add_argument("--calibration-source",required=True,help="Reference for sensor model parameters")
    a.add_argument("--uavs",type=int,default=2)
    a.add_argument("--steps",type=int,default=30)
    a.add_argument("--budget-m",type=float,default=2000)
    a.add_argument("--seeds",type=int,default=20)
    a.add_argument("--weight",type=float,default=.2)
    args=a.parse_args()
    if not (-90<=args.start[0]<=90 and -180<=args.start[1]<=180 and 1<=args.seeds<=1000 and 1<=args.uavs<=20 and 1<=args.steps<=1000 and args.budget_m>0 and .5<args.sensitivity<1 and .5<args.specificity<1 and args.weight>=0 and args.calibration_source.strip()):
        a.error("Invalid experiment settings")
    roads,truth,sources=load_inputs(args.db,args.labels)
    args.out.mkdir(parents=True,exist_ok=False)
    snapshot={"geometry":roads,"truth":truth,"sources":sources}
    (args.out/"inputs.json").write_text(json.dumps(snapshot,sort_keys=True),encoding="utf-8")
    config=vars(args).copy()
    config.update(kind="simulation",ground_truth="user-supplied; provenance not independently verified",labels_sha256=sha(args.labels),inputs_sha256=sha(args.out/"inputs.json"),limitations="2D straight-line travel, no obstacles/energy/flight dynamics; conditionally independent binary sensor model; fixed ground truth")
    (args.out/"manifest.json").write_text(json.dumps(config,default=str,indent=2),encoding="utf-8")
    metrics=[]
    with (args.out/"trace.jsonl").open("w",encoding="utf-8") as f:
        for seed in range(args.seeds):
            for policy in ("active","nearest","fixed"):
                row,trace=simulate(roads,truth,tuple(args.start),seed,policy,args.uavs,args.steps,args.budget_m,args.sensitivity,args.specificity,args.weight)
                metrics.append(row)
                for event in trace: f.write(json.dumps(dict(seed=seed,policy=policy,origin="simulation",**event))+"\n")
    with (args.out/"metrics.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(metrics[0]));w.writeheader();w.writerows(metrics)
    summary={}
    for policy in ("active","nearest","fixed"):
        rows=[r for r in metrics if r["policy"]==policy]
        summary[policy]={k:{"mean":statistics.mean(r[k] for r in rows),"sample_sd":statistics.stdev(r[k] for r in rows) if len(rows)>1 else None} for k in rows[0] if k not in ("seed","policy")}
    (args.out/"summary.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2))

if __name__=="__main__": main()
