"""Capacity-constrained predictive follow-up decisions on archived SUMO.
Exact expected marginal value of one observation for a top-K Bayes action.
The multi-observation viewpoint score is an additive approximation.
"""
import argparse,csv,json,math,random,statistics
from pathlib import Path
from .active_traffic import snapshots
from .decision_perception import forecast,fit_transition,TIMES
from .core import update,information_gain
from .dynamic_perception import view_quality

POLICIES=("capacity_voi","entropy","risk","nearest","prior_only")

def top_k(probs,k,miss,alarm):
    return set(sorted((x for x,p in probs.items() if miss*p>alarm*(1-p)),key=lambda x:(-probs[x],x))[:k])

def utility(p,miss,alarm):
    return max(0.,miss*p-alarm*(1-p))

def marginal(p,q,transition,horizon,cutoff,miss,alarm):
    # For one observed target, exact improvement in optimal expected utility
    # relative to the best excluded/replaceable alternative.
    prob=p*q+(1-p)*(1-q)
    def benefit(v):return max(0.,utility(forecast(v,transition,horizon),miss,alarm)-cutoff)
    return max(0.,prob*benefit(update(p,True,q,q))+(1-prob)*benefit(update(p,False,q,q))-benefit(p))

def cutoffs(pred,k,miss,alarm):
    if not 1<=k<=len(pred):raise ValueError("Invalid capacity")
    ranked=sorted(pred,key=lambda x:(-utility(pred[x],miss,alarm),x))
    gains=[utility(pred[x],miss,alarm) for x in ranked]+[0.]
    return {x:gains[k] if i<k else gains[k-1] for i,x in enumerate(ranked)}

def simulate(points,states,transition,seed,policy,horizon,k,miss=5.,alarm=1.,budget=700.,radius=100.,max_move=60.,uavs=2):
    if policy not in POLICIES or not points or not 1<=k<=len(points) or horizon<1 or miss<=0 or alarm<=0 or min(budget,radius,max_move,uavs)<=0:raise ValueError("Invalid scenario")
    ids=sorted(points);times=sorted(states)
    if len(times)<=horizon or any(set(s["truth"])!=set(ids) for s in states.values()):raise ValueError("Invalid truth")
    center=tuple(statistics.mean(p[i] for p in points.values()) for i in range(2))
    candidates=[center]+[points[x] for x in ids]
    pos=[center]*uavs;spent=[0.]*uavs;seen={x:0 for x in ids}
    a,b=transition;prior=a/(1-b+a) if 1-b+a else .1
    belief={x:prior for x in ids};loss=[];regret=[];briers=[];flagged=tp=fp=fn=0
    for i,t in enumerate(times[:-horizon]):
        if i:belief={x:forecast(p,transition,1) for x,p in belief.items()}
        for u in range(uavs if policy!="prior_only" else 0):
            remaining=min(max_move,max(0.,budget-spent[u]))
            def toward(goal):
                d=math.dist(pos[u],goal);f=min(1.,remaining/d) if d else 0.
                return tuple(a+f*(b-a) for a,b in zip(pos[u],goal))
            options={toward(goal) for goal in candidates}|{pos[u]}
            def visible(x):return [(j,view_quality(math.dist(x,points[j]),radius)) for j in ids if math.dist(x,points[j])<radius]
            preds={j:forecast(p,transition,horizon) for j,p in belief.items()}
            limits=cutoffs(preds,k,miss,alarm)
            if policy=="nearest":target=toward(points[min(ids,key=lambda j:(seen[j],math.dist(pos[u],points[j]),j))])
            else:
                def score(x):
                    s=0.
                    for j,q in visible(x):
                        if policy=="capacity_voi":s+=marginal(belief[j],q,transition,horizon,limits[j],miss,alarm)
                        elif policy=="entropy":s+=information_gain(belief[j],q,q)
                        else:s+=preds[j]*(2*q-1)/(1+seen[j])
                    return s
                target=min(options,key=lambda x:(-round(score(x),12),math.dist(pos[u],x),x))
            spent[u]+=math.dist(pos[u],target);pos[u]=target
            for j,q in visible(target):
                truth=states[t]["truth"][j]
                positive=random.Random(f"{seed}:{t}:{u}:{j}").random()<(q if truth else 1-q)
                belief[j]=update(belief[j],positive,q,q);seen[j]+=1
        future=states[times[i+horizon]]["truth"]
        predictions={j:forecast(p,transition,horizon) for j,p in belief.items()}
        actions=top_k(predictions,k,miss,alarm)
        positives=sum(future.values());hit=sum(future[j] for j in actions)
        false=len(actions)-hit;missed=positives-hit
        actual=missed*miss+false*alarm;oracle=max(0,positives-k)*miss
        loss.append(actual/len(ids));regret.append((actual-oracle)/len(ids))
        briers.append(statistics.mean((predictions[j]-future[j])**2 for j in ids))
        flagged+=len(actions);tp+=hit;fp+=false;fn+=missed
    return {"loss":statistics.mean(loss),"oracle_regret":statistics.mean(regret),"brier":statistics.mean(briers),"coverage":sum(n>0 for n in seen.values())/len(ids),"travel_m":sum(spent),"flags":flagged,"tp":tp,"fp":fp,"fn":fn}

def run(calibration,validation,out):
    _,train,train_sha=snapshots(calibration,TIMES,25);transition=fit_transition(train)
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    roots=sorted(p for p in Path(validation).rglob("scenario-*") if p.is_dir() and (p/"run"/"trajectories.xml").is_file())
    if len(roots)!=6:raise ValueError("Expected six scenarios")
    rows=[];sources=[]
    for i,root in enumerate(roots):
        points,states,checksum=snapshots(root,TIMES,25)
        if checksum==train_sha or checksum in sources:raise ValueError("Repeated source")
        sources.append(checksum)
        for h in (1,3):
            for k in (3,10):
                for seed in range(4000,4003):
                    for policy in POLICIES:
                        m=simulate(points,states,transition,seed,policy,h,k,miss=20.)
                        rows.append(dict(scenario=i,horizon_steps=h,capacity=k,seed=seed,policy=policy,**m))
    with (out/"metrics.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    summary={}
    for h in (1,3):
        for k in (3,10):
            g=[r for r in rows if r["horizon_steps"]==h and r["capacity"]==k]
            summary[f"{h}:{k}"]={p:{m:statistics.mean(r[m] for r in g if r["policy"]==p) for m in ("loss","oracle_regret","brier","coverage","travel_m","flags","tp","fp","fn")} for p in POLICIES}
    result={"origin":"simulation","runs":len(rows),"scenario_count":6,"transition_p01_p11":transition,"calibration_fcd_sha256":train_sha,"evaluation_fcd_sha256":sources,"epoch_seconds":20,"miss_cost":20,"false_alarm_cost":1,"capacity":[3,10],"summary":summary,"limitations":"Hypothetical capped follow-up flags, not actual interventions or pavement costs. Same previously examined scenarios, exploratory analysis after negative experiment. Exact single-target marginal with additive viewpoint approximation; no full multi-agent POMDP, real-world validation or novelty claim."}
    (out/"summary.json").write_text(json.dumps(result,indent=2,allow_nan=False));print(json.dumps(result,indent=2));return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--calibration",required=True,type=Path);p.add_argument("--validation",required=True,type=Path);p.add_argument("--out",required=True,type=Path)
    a=p.parse_args();run(a.calibration,a.validation,a.out)
