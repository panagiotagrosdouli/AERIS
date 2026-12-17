"""Frozen-policy evaluation across newly executed SUMO demand scenarios.
Independent simulation realizations on the same road network, not external field validation.
"""
import argparse,csv,json,math,random,statistics,subprocess,sys
from pathlib import Path
from .active_traffic import snapshots
from .dynamic_perception import simulate
from .coverage_study import aggregate
from .benchmark import sha

SCENARIOS=((101,4),(102,4),(103,8),(104,8),(105,12),(106,12))
POLICIES=("active","coverage_active","nearest","fixed","prior_only")
TIMES=tuple(range(600,900,20))

def prior_score(states,p=.1):
    if not states or not 0<p<1:raise ValueError("Invalid prior experiment")
    from .core import entropy
    truths=[s["truth"] for s in states.values()]
    if not truths[0] or any(set(t)!=set(truths[0]) for t in truths):raise ValueError("Inconsistent truth")
    return {"mean_brier":statistics.mean(statistics.mean((p-y)**2 for y in t.values()) for t in truths),"mean_entropy_bits":len(truths[0])*entropy(p),"coverage":0.,"travel_m":0.,"observations":0}

def paired_differences(rows,policy,baseline,metric):
    a={(r["scenario"],r["seed"]):r[metric] for r in rows if r["policy"]==policy}
    b={(r["scenario"],r["seed"]):r[metric] for r in rows if r["policy"]==baseline}
    if not a or set(a)!=set(b):raise ValueError("Incomplete paired evaluation")
    groups={}
    for k in sorted(a):groups.setdefault(k[0],[]).append(a[k]-b[k])
    means=[statistics.mean(v) for v in groups.values()]
    return {"mean_difference":statistics.mean(means),"scenario_mean_differences":dict(zip(groups,means)),"min_scenario_difference":min(means),"max_scenario_difference":max(means),"scenario_count":len(means)}

def run(osm,out,seeds=10):
    if not 2<=seeds<=100:raise ValueError("Invalid seed count")
    osm=Path(osm).resolve();out=Path(out).resolve()
    if not osm.is_file():raise ValueError("Original OSM extract required")
    out.mkdir(parents=True,exist_ok=False)
    config={"origin":"simulation","status":"running","osm_sha256":sha(osm),"scenarios":[{"sumo_seed":s,"departure_period_s":p} for s,p in SCENARIOS],"sensor_seeds":list(range(2000,2000+seeds)),"times_s":TIMES,"frozen_parameters":{"coverage_weight":1.0,"prior":.1,"radius_m":100,"per_uav_budget_m":700,"max_move_m":60,"uavs":2,"persistence":.85,"weight":.05},"limitations":"New demand realizations, same OSM network and hypothetical SUMO demand/sensor assumptions. Stopped vehicles may be routine traffic stops, not hazards. Prior-only uses no sensor information or travel; compare Brier, not coverage. Scenario means are descriptive; no field validation or generalization to other cities."}
    def save(): (out/"manifest.json").write_text(json.dumps(config,indent=2))
    save();rows=[];details=[]
    try:
        for index,(traffic_seed,period) in enumerate(SCENARIOS):
            folder=out/f"scenario-{index}"
            subprocess.run([sys.executable,"-m","aeris.sumo_scenario","--osm",str(osm),"--out",str(folder),"--period",str(period),"--end","900","--seed",str(traffic_seed)],check=True)
            points,states,checksum=snapshots(folder,TIMES,25)
            positives=[sum(s["truth"].values()) for s in states.values()]
            prior=prior_score(states)
            details.append({"scenario":index,"sumo_seed":traffic_seed,"period_s":period,"fcd_sha256":checksum,"junction_count":len(points),"positive_counts":positives})
            for seed in range(2000,2000+seeds):
                for policy in POLICIES:
                    m=prior if policy=="prior_only" else simulate(points,states,seed,policy,coverage_weight=1.)[0]
                    rows.append(dict(scenario=index,sumo_seed=traffic_seed,period_s=period,seed=seed,policy=policy,**{k:v for k,v in m.items() if k not in ("seed","policy")}))
        if len({x["fcd_sha256"] for x in details})!=len(SCENARIOS):raise ValueError("Duplicate traffic realizations")
        with (out/"metrics.csv").open("w",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
        result={"origin":"simulation","runs":len(rows),"scenario_count":len(details),"scenarios":details,"summary":{p:aggregate([r for r in rows if r["policy"]==p]) for p in POLICIES},"paired_coverage_active_minus":{b:{m:paired_differences(rows,"coverage_active",b,m) for m in ("mean_brier","coverage","travel_m")} for b in POLICIES if b!="coverage_active"},"limitations":config["limitations"]}
        (out/"summary.json").write_text(json.dumps(result,indent=2,allow_nan=False));config["status"]="completed";print(json.dumps(result,indent=2));return result
    except Exception:
        config["status"]="failed";raise
    finally:save()

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--osm",required=True,type=Path);p.add_argument("--out",required=True,type=Path);p.add_argument("--seeds",type=int,default=10)
    a=p.parse_args();run(a.osm,a.out,a.seeds)
