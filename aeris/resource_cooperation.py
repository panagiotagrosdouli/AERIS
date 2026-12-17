"""Cooperative decision-aware sensing with a bounded energy/link abstraction.

All power, link, sensing and cost constants are assumptions. SUMO traffic is
archived simulation output. No actual radio, battery, flight or safety validation.
"""
import argparse,csv,json,math,random,statistics
from pathlib import Path
from .active_traffic import snapshots
from .decision_perception import forecast,fit_transition,TIMES
from .capacity_voi import cutoffs,marginal,top_k
from .core import update,information_gain
from .dynamic_perception import view_quality

POLICIES=("cooperative_voi","independent_voi","cooperative_entropy","prior_only")
ADAPTIVE_POLICIES=("adaptive_voi",)+POLICIES
EPOCH_S=20
HOVER_J=2000.
MOVE_J_PER_M=8.
OBS_TX_J=7.
MAX_MOVE=60.
RADIUS=100.
MISS=20.
ALARM=1.

def link_probability(position,rsus):
    d=min(math.dist(position,x) for x in rsus)
    return .98*math.exp(-d/150.)

def expected_repeat_gain(p,q,transition,horizon,cutoff,previous):
    """Expected marginal VoI before any reserved packet outcome is known.

    previous holds (sensor quality, delivery probability) pairs only.
    Fixed competing-target cutoff: an additive approximation for joint actions.
    """
    if len(previous)>7:raise ValueError("Too many pending measurements")
    if any(not .5<=quality<=1 or not 0<=delivery<=1 for quality,delivery in previous):raise ValueError("Invalid pending observation")
    branches=[(1.,p)]
    for quality,delivery in previous:
        new=[]
        for weight,belief in branches:
            prob=belief*quality+(1-belief)*(1-quality)
            for w,z in ((1-delivery,belief),(delivery*prob,update(belief,True,quality,quality)),(delivery*(1-prob),update(belief,False,quality,quality))):
                if w>0:new.append((weight*w,z))
        branches=new
    return sum(w*marginal(z,q,transition,horizon,cutoff,MISS,ALARM) for w,z in branches)

def simulate(points,states,transition,seed,policy,energy_j,packet_cap,uavs=2,capacity=10):
    if policy not in ADAPTIVE_POLICIES or not points or not isinstance(packet_cap,int) or packet_cap<1 or uavs<1 or not 1<=capacity<=len(points):raise ValueError("Invalid design")
    ids=sorted(points);times=sorted(states);epochs=len(times)-1
    if epochs<2 or any(b-a!=EPOCH_S for a,b in zip(times,times[1:])) or any(set(s["truth"])!=set(ids) for s in states.values()) or energy_j<epochs*HOVER_J:raise ValueError("Invalid epochs or energy")
    center=tuple(statistics.mean(p[i] for p in points.values()) for i in range(2))
    candidates=[center]+[points[k] for k in ids];rsus=list(points.values())
    pos=[center]*uavs;spent=[0.]*uavs;travel=[0.]*uavs
    a,b=transition;prior=a/(1-b+a) if 1-b+a else .1
    beliefs={k:prior for k in ids};pending=[];seen=set()
    attempted=delivered=overlap=0;loss=[];briers=[];regret=[];trace=[]
    for i,t in enumerate(times[:-1]):
        if i:
            # Previous-epoch observations arrive before propagation. Each is fused once.
            for k,positive,q in pending:
                beliefs[k]=update(beliefs[k],positive,q,q);seen.add(k)
            beliefs={k:forecast(p,transition,1) for k,p in beliefs.items()}
        pending=[];reserved=set();planned={}
        predicted={k:forecast(p,transition,1) for k,p in beliefs.items()}
        # Current transmissions cannot affect the current decision: one-epoch delay.
        actions=top_k(predicted,capacity,MISS,ALARM)
        truth_future=states[times[i+1]]["truth"]
        hit=sum(truth_future[k] for k in actions);positives=sum(truth_future.values())
        actual=MISS*(positives-hit)+ALARM*(len(actions)-hit)
        loss.append(actual/len(ids));regret.append((actual-MISS*max(0,positives-capacity))/len(ids))
        briers.append(statistics.mean((predicted[k]-truth_future[k])**2 for k in ids))
        # New samples affect decisions only in the following epoch.
        next_pred={k:forecast(p,transition,2) for k,p in beliefs.items()}
        limits=cutoffs(next_pred,capacity,MISS,ALARM)
        for u in range(uavs if policy!="prior_only" and i<epochs-1 else 0):
            remaining=max(0.,energy_j-spent[u]-(epochs-i)*HOVER_J)
            move_limit=min(MAX_MOVE,remaining/MOVE_J_PER_M)
            def toward(goal):
                d=math.dist(pos[u],goal);f=min(1.,move_limit/d) if d else 0.
                return tuple(a+f*(b-a) for a,b in zip(pos[u],goal))
            options={toward(g) for g in candidates}|{pos[u]}
            def evaluate(x):
                distance=math.dist(pos[u],x);link=link_probability(x,rsus)
                n=max(0,min(packet_cap,math.floor((remaining-distance*MOVE_J_PER_M+1e-8)/OBS_TX_J)))
                vals=[]
                for k in ids:
                    d=math.dist(x,points[k])
                    if d>=RADIUS or (policy in ("cooperative_voi","cooperative_entropy") and k in reserved):continue
                    q=view_quality(d,RADIUS)
                    gain=information_gain(beliefs[k],q,q) if policy=="cooperative_entropy" else marginal(beliefs[k],q,transition,2,limits[k],MISS,ALARM)
                    if policy=="adaptive_voi":gain=expected_repeat_gain(beliefs[k],q,transition,2,limits[k],planned.get(k,[]))
                    vals.append((gain,k,q))
                best=sorted(vals,key=lambda v:(-v[0],v[1]))[:n]
                # Roundoff cannot justify movement with zero information value.
                best=[v for v in best if v[0]>1e-12]
                return link*sum(v[0] for v in best),distance,best,link
            x=min(options,key=lambda x:(-round(evaluate(x)[0],12),math.dist(pos[u],x),x))
            gain,d,chosen,link=evaluate(x)
            if not chosen:x=pos[u];gain,d,chosen,link=evaluate(x)
            spent[u]+=HOVER_J+d*MOVE_J_PER_M+len(chosen)*OBS_TX_J;travel[u]+=d;pos[u]=x
            received=[]
            for _,k,q in chosen:
                overlap+=int(k in reserved);reserved.add(k);attempted+=1
                planned.setdefault(k,[]).append((q,link))
                positive=random.Random(f"{seed}:{t}:{u}:{k}:sensor").random()<(q if states[t]["truth"][k] else 1-q)
                if random.Random(f"{seed}:{t}:{u}:{k}:link").random()<link:
                    pending.append((k,positive,q));delivered+=1;received.append(k)
            trace.append({"epoch_s":t,"uav":u,"xy_m":x,"energy_j":spent[u],"attempted_ids":[k for _,k,q in chosen],"delivered_ids":received})
        if policy!="prior_only" and i==epochs-1:
            for u in range(uavs):spent[u]+=HOVER_J
    if any(s>energy_j+1e-6 for s in spent):raise ValueError("Energy cap violated")
    return {"loss":statistics.mean(loss),"oracle_regret":statistics.mean(regret),"brier":statistics.mean(briers),"coverage":len(seen)/len(ids),"energy_j":sum(spent),"travel_m":sum(travel),"attempted":attempted,"delivered":delivered,"duplicate_attempts":overlap},trace

def run(calibration,validation,out,adaptive=False):
    policies=ADAPTIVE_POLICIES if adaptive else POLICIES
    seeds=range(7000,7003) if adaptive else range(6000,6003)
    _,train,train_sha=snapshots(calibration,TIMES,25);transition=fit_transition(train)
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    roots=sorted(p for p in Path(validation).rglob("scenario-*") if p.is_dir() and (p/"run"/"trajectories.xml").is_file())
    if len(roots)!=6:raise ValueError("Expected six distinct scenarios")
    rows=[];sources=[]
    for i,root in enumerate(roots):
        points,states,checksum=snapshots(root,TIMES,25)
        if checksum in sources or checksum==train_sha:raise ValueError("Repeated source")
        sources.append(checksum)
        for energy in (64000.,70000.):
            for cap in (2,6):
                for seed in seeds:
                    for policy in policies:
                        m,_=simulate(points,states,transition,seed,policy,energy,cap)
                        rows.append(dict(scenario=i,energy_budget_j=energy,packet_cap=cap,seed=seed,policy=policy,**m))
    with (out/"metrics.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    summary={}
    metrics=("loss","oracle_regret","brier","coverage","energy_j","travel_m","attempted","delivered","duplicate_attempts")
    for energy in (64000.,70000.):
        for cap in (2,6):
            g=[r for r in rows if r["energy_budget_j"]==energy and r["packet_cap"]==cap]
            summary[f"{int(energy)}:{cap}"]={p:{m:statistics.mean(r[m] for r in g if r["policy"]==p) for m in metrics} for p in policies}
    result={"origin":"simulation","runs":len(rows),"scenario_count":6,"calibration_fcd_sha256":train_sha,"evaluation_fcd_sha256":sources,"transition_p01_p11":transition,"assumptions":{"epoch_s":EPOCH_S,"hover_j_per_epoch":HOVER_J,"move_j_per_m":MOVE_J_PER_M,"sense_tx_j":OBS_TX_J,"link_probability":"0.98*exp(-distance_to_nearest_hypothetical_RSU_m/150)","delay_epochs":1,"capacity":10,"miss_cost":MISS,"alarm_cost":ALARM,"uavs":2,"energy_budgets_j":[64000,70000],"packets_per_epoch":[2,6]},"summary":summary,"limitations":"Previously examined SUMO demand scenarios; stopped vehicle proxy not road damage. Abstract energy budget with mandatory hover reserve, no return-to-base, landing, battery dynamics or obstacle model. Hypothetical RSU at each traffic-light junction, independent packet losses, one-epoch delivery, no real radio protocol. Centralized sequential reservation of same-epoch tasks only; independent baseline uses same prior and link model but no reservations. Additive marginal VoI score, no optimal joint planning or actual interventions. Prior-only uses no UAV energy."}
    if adaptive:
        result["assumptions"]["sensor_seeds"]=list(seeds)
        result["assumptions"]["adaptive_rule"]="Expected single-target marginal VoI over all reserved packet outcomes, including non-delivery; fixed competing-target cutoff, no same-epoch measurement outcome access."
        result["limitations"]+=" Adaptive repeat estimates integrate conditionally independent observation and delivery outcomes; no hard prohibition on repeats. Previous scenarios used for development; no independent validation."
    (out/"summary.json").write_text(json.dumps(result,indent=2,allow_nan=False));print(json.dumps(result,indent=2));return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--calibration",required=True,type=Path);p.add_argument("--validation",required=True,type=Path);p.add_argument("--out",required=True,type=Path)
    p.add_argument("--adaptive",action="store_true")
    a=p.parse_args();run(a.calibration,a.validation,a.out,a.adaptive)
