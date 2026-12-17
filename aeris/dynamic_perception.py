"""Dynamic, multi-target sensing experiment on archived SUMO traffic.

A stopped vehicle proxy is not a hazard. Detection range, noise, persistence and
movement constraints are hypothetical, not calibrated flight or camera models.
"""
import argparse,csv,json,math,random,statistics
from pathlib import Path
from .active_traffic import snapshots
from .core import update,entropy,information_gain

POLICIES=("active","nearest","fixed")
SUPPORTED=POLICIES+("coverage_active",)

def view_quality(distance,radius):
    return .5+.45*max(0.,1-distance/radius)

def simulate(points,states,seed,policy,*,radius=100.,max_move=60.,budget=700.,persistence=.85,base_rate=.1,weight=.05,uavs=2,coverage_weight=.3):
    if policy not in SUPPORTED or not points or not states or not (radius>0 and max_move>0 and budget>0 and 0<=persistence<=1 and 0<base_rate<1 and weight>=0 and coverage_weight>=0 and uavs>=1):
        raise ValueError("Invalid scenario")
    ids=sorted(points)
    center=tuple(statistics.mean(p[i] for p in points.values()) for i in range(2))
    candidates=[center]+[points[k] for k in ids]
    # Include bounded intermediate viewpoints to avoid trapping at sparse junctions.
    pos=[center]*uavs;spent=[0.]*uavs;belief={k:base_rate for k in ids};seen={k:0 for k in ids}
    trace=[];scores=[]
    for t,state in sorted(states.items()):
        truth=state["truth"]
        if set(truth)!=set(ids):raise ValueError("Snapshot keys differ")
        belief={k:persistence*p+(1-persistence)*base_rate for k,p in belief.items()}
        for u in range(uavs):
            remaining=min(max_move,max(0.,budget-spent[u]))
            options=set()
            for goal in candidates:
                distance=math.dist(pos[u],goal)
                fraction=min(1.,remaining/distance) if distance else 0.
                options.add(tuple(a+fraction*(b-a) for a,b in zip(pos[u],goal)))
            def visible(x):
                return [(k,view_quality(math.dist(x,points[k]),radius)) for k in ids if math.dist(x,points[k])<radius]
            if policy in ("active","coverage_active"):
                def score(x):
                    gain=sum(information_gain(belief[k],q,q) for k,q in visible(x))
                    novelty=sum((2*q-1)/(1+seen[k]) for k,q in visible(x)) if policy=="coverage_active" else 0.
                    return gain+coverage_weight*novelty-weight*math.dist(pos[u],x)/max_move
                target=min(options,key=lambda x:(-score(x),math.dist(pos[u],x),x))
            else:
                goal=min(ids,key=lambda k:(seen[k],math.dist(pos[u],points[k]),k)) if policy=="nearest" else min(ids,key=lambda k:(seen[k],k))
                d=math.dist(pos[u],points[goal]);f=min(1.,remaining/d) if d else 0.
                target=tuple(a+f*(b-a) for a,b in zip(pos[u],points[goal]))
            travel=math.dist(pos[u],target);spent[u]+=travel;pos[u]=target
            observed=[]
            for k,q in visible(target):
                positive=random.Random(f"{seed}:{t}:{u}:{k}").random()<(q if truth[k] else 1-q)
                belief[k]=update(belief[k],positive,q,q);seen[k]+=1
                observed.append(k)
            trace.append({"time_s":t,"uav":u,"xy_m":target,"travel_m":travel,"observed_ids":observed})
        scores.append({"brier":statistics.mean((belief[k]-truth[k])**2 for k in ids),"entropy_bits":sum(entropy(p) for p in belief.values())})
    return {"policy":policy,"seed":seed,"mean_brier":statistics.mean(x["brier"] for x in scores),"mean_entropy_bits":statistics.mean(x["entropy_bits"] for x in scores),"coverage":sum(n>0 for n in seen.values())/len(ids),"travel_m":sum(spent),"observations":sum(seen.values())},trace

def run(root,out,seeds=10):
    if not 1<=seeds<=100:raise ValueError("Invalid seed count")
    times=list(range(300,900,20));points,states,checksum=snapshots(root,times,25)
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    manifest={"origin":"simulation","source_fcd_sha256":checksum,"truth":"Stopped SUMO vehicle within 25 m of junction","times_s":times,"seeds":seeds,"uavs":2,"view_radius_m":100,"max_move_per_epoch_m":60,"per_uav_budget_m":700,"prior_base_rate":.1,"per_epoch_persistence":.85,"weight":.05,"limitations":"Hypothetical distance-dependent symmetric sensor, no occlusion, no camera imagery or collision dynamics, sequential sensing at sampled epochs. Baselines share the sensor model and budgets. No field hazard or flight validation."}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2))
    rows=[]
    with (out/"trace.jsonl").open("w") as f:
        for seed in range(seeds):
            for policy in POLICIES:
                m,tr=simulate(points,states,seed,policy);rows.append(m)
                for x in tr:f.write(json.dumps(dict(seed=seed,policy=policy,origin="simulation",**x))+"\n")
    with (out/"metrics.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    summary={}
    for policy in POLICIES:
        group=[r for r in rows if r["policy"]==policy]
        summary[policy]={k:{"mean":statistics.mean(r[k] for r in group),"sample_sd":statistics.stdev(r[k] for r in group) if len(group)>1 else None} for k in ("mean_brier","mean_entropy_bits","coverage","travel_m","observations")}
    result={"origin":"simulation","runs":len(rows),"epochs":len(times),"summary":summary}
    (out/"summary.json").write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--traffic",required=True,type=Path);p.add_argument("--out",required=True,type=Path);p.add_argument("--seeds",type=int,default=10)
    a=p.parse_args();run(a.traffic,a.out,a.seeds)
