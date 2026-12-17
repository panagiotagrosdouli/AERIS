"""Bayesian expected sample information for a simulated binary decision.

Traffic proxy only: a stopped vehicle near a junction. Neither a damage model
nor a road maintenance cost estimate. No action affects SUMO trajectories.
"""
import argparse,csv,json,math,random,statistics
from pathlib import Path
from .active_traffic import snapshots
from .core import update,information_gain
from .dynamic_perception import view_quality

POLICIES=("predictive_voi","current_voi","entropy","risk","nearest","prior_only")
TIMES=list(range(300,900,20))

def forecast(p,transition,horizon):
    a,b=transition
    if not (0<=p<=1 and 0<=a<=1 and 0<=b<=1 and isinstance(horizon,int) and horizon>=0):raise ValueError("Invalid forecast")
    for _ in range(horizon):p=a*(1-p)+b*p
    return p

def fit_transition(states):
    times=sorted(states)
    if len(times)<2:raise ValueError("At least two epochs required")
    counts=[[1,1],[1,1]] # Laplace smoothing, not observed counts
    for t,u in zip(times,times[1:]):
        a,b=states[t]["truth"],states[u]["truth"]
        if set(a)!=set(b):raise ValueError("Inconsistent junctions")
        for k in a:counts[a[k]][b[k]]+=1
    return tuple(row[1]/sum(row) for row in counts)

def risk(p,miss,alarm):
    return min(p*miss,(1-p)*alarm)

def decision(p,miss,alarm):
    return p*miss>=(1-p)*alarm

def voi(p,q,transition,horizon,miss,alarm):
    prob=p*q+(1-p)*(1-q)
    before=risk(forecast(p,transition,horizon),miss,alarm)
    after=sum(w*risk(forecast(update(p,y,q,q),transition,horizon),miss,alarm) for y,w in ((True,prob),(False,1-prob)))
    return max(0.,before-after)

def simulate(points,states,transition,seed,policy,horizon,miss,alarm=1.,budget=700.,radius=100.,max_move=60.,uavs=2):
    if policy not in POLICIES or not points or horizon<1 or miss<=0 or alarm<=0 or budget<=0 or radius<=0 or max_move<=0 or uavs<1:raise ValueError("Invalid scenario")
    ids=sorted(points);times=sorted(states)
    if len(times)<=horizon:raise ValueError("Too few epochs")
    if any(set(s["truth"])!=set(ids) for s in states.values()):raise ValueError("Inconsistent truth")
    center=tuple(statistics.mean(p[i] for p in points.values()) for i in range(2))
    candidates=[center]+[points[k] for k in ids]
    pos=[center]*uavs;spent=[0.]*uavs;seen={k:0 for k in ids}
    a,b=transition;prior=a/(1-b+a) if 1-b+a else .1
    belief={k:prior for k in ids};loss=[];briers=[];false_alarms=misses=positives=0
    trace=[]
    for i,t in enumerate(times[:-horizon]):
        if i:belief={k:forecast(p,transition,1) for k,p in belief.items()}
        for u in range(uavs if policy!="prior_only" else 0):
            remaining=min(max_move,max(0.,budget-spent[u]))
            def toward(goal):
                d=math.dist(pos[u],goal);f=min(1.,remaining/d) if d else 0.
                return tuple(a+f*(b-a) for a,b in zip(pos[u],goal))
            options={toward(goal) for goal in candidates}|{pos[u]}
            def visible(x):return [(k,view_quality(math.dist(x,points[k]),radius)) for k in ids if math.dist(x,points[k])<radius]
            if policy=="nearest":
                target=toward(points[min(ids,key=lambda k:(seen[k],math.dist(pos[u],points[k]),k))])
            else:
                def score(x):
                    gain=0.
                    for k,q in visible(x):
                        p=belief[k]
                        if policy=="predictive_voi":gain+=voi(p,q,transition,horizon,miss,alarm)
                        elif policy=="current_voi":gain+=voi(p,q,transition,0,miss,alarm)
                        elif policy=="entropy":gain+=information_gain(p,q,q)
                        else:gain+=forecast(p,transition,horizon)*(2*q-1)/(1+seen[k])
                    return gain
                target=min(options,key=lambda x:(-score(x),math.dist(pos[u],x),x))
            spent[u]+=math.dist(pos[u],target);pos[u]=target
            observed=[]
            for k,q in visible(target):
                truth=states[t]["truth"][k]
                positive=random.Random(f"{seed}:{t}:{u}:{k}").random()<(q if truth else 1-q)
                belief[k]=update(belief[k],positive,q,q);seen[k]+=1;observed.append(k)
            trace.append({"time_s":t,"uav":u,"xy_m":target,"observed_ids":observed})
        # Score future truth only AFTER all choices and posterior updates.
        future=states[times[i+horizon]]["truth"]
        predictions={k:forecast(p,transition,horizon) for k,p in belief.items()}
        actions={k:decision(p,miss,alarm) for k,p in predictions.items()}
        fp=sum(actions[k] and not future[k] for k in ids);fn=sum(not actions[k] and future[k] for k in ids)
        false_alarms+=fp;misses+=fn;positives+=sum(future.values())
        loss.append((fp*alarm+fn*miss)/len(ids))
        briers.append(statistics.mean((predictions[k]-future[k])**2 for k in ids))
    return {"loss":statistics.mean(loss),"brier":statistics.mean(briers),"coverage":sum(n>0 for n in seen.values())/len(ids),"travel_m":sum(spent),"false_alarms":false_alarms,"misses":misses,"positive_targets":positives,"decisions":len(loss)*len(ids)},trace

def run(calibration,validation,out):
    _,train,train_sha=snapshots(calibration,TIMES,25)
    transition=fit_transition(train)
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    roots=sorted(Path(validation).rglob("scenario-*"))
    roots=[p for p in roots if p.is_dir() and (p/"run"/"trajectories.xml").is_file()]
    if len(roots)!=6:raise ValueError("Expected six archived SUMO scenarios")
    rows=[];sources=[]
    for index,root in enumerate(roots):
        points,states,checksum=snapshots(root,TIMES,25)
        if checksum==train_sha or checksum in sources:raise ValueError("Repeated source")
        sources.append(checksum)
        for horizon in (1,3):
            for miss in (5.,20.):
                for seed in range(3000,3003):
                    for policy in POLICIES:
                        m,_=simulate(points,states,transition,seed,policy,horizon,miss)
                        rows.append(dict(scenario=index,horizon_steps=horizon,miss_cost=miss,seed=seed,policy=policy,**m))
    with (out/"metrics.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    summary={}
    for h in (1,3):
        for miss in (5.,20.):
            group=[r for r in rows if r["horizon_steps"]==h and r["miss_cost"]==miss]
            summary[f"{h}:{int(miss)}"]={p:{k:statistics.mean(r[k] for r in group if r["policy"]==p) for k in ("loss","brier","coverage","travel_m","false_alarms","misses")} for p in POLICIES}
    result={"origin":"simulation","runs":len(rows),"scenario_count":6,"transition_p01_p11":transition,"calibration_fcd_sha256":train_sha,"evaluation_fcd_sha256":sources,"epoch_seconds":20,"miss_costs":[5,20],"false_alarm_cost":1,"summary":summary,"limitations":"Hypothetical binary follow-up decision about future stopped-vehicle proxy. Costs are dimensionless assumptions, not euros or actual maintenance costs. Fitted homogeneous Markov model on old SUMO scenario; six previously examined scenarios and new sensor seeds, exploratory evaluation. No interventions, calibrated deterioration, real sensors or flight dynamics. No full POMDP or claim of novelty."}
    (out/"summary.json").write_text(json.dumps(result,indent=2,allow_nan=False));print(json.dumps(result,indent=2));return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--calibration",required=True,type=Path);p.add_argument("--validation",required=True,type=Path);p.add_argument("--out",required=True,type=Path)
    a=p.parse_args();run(a.calibration,a.validation,a.out)
