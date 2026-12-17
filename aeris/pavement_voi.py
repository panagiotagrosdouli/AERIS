"""Retrospective active inspection of observed annual pavement PCI.

The survey label is real; binary observations, review costs and budgets are
hypothetical. No UAV route or maintenance intervention is simulated here.
"""
import argparse,csv,json,math,random,statistics
from pathlib import Path
from .ontario_inventory import run as retrieve
from .ontario_temporal import HISTORY,history_csv
from .ontario_forecast import load,match,EXPECTED
from .capacity_voi import cutoffs,marginal,top_k
from .core import update,entropy
from .benchmark import sha

POLICIES=("decision_voi","entropy","risk","random","prior_only")
THRESHOLD=60.
MISS=5.
ALARM=1.

def simulate(priors,truth,seed,policy,q,budget,capacity):
    if policy not in POLICIES or set(priors)!=set(truth) or not priors or not .5<q<=1 or not 0<=budget<=len(priors) or not 1<=capacity<=len(priors):raise ValueError("Invalid experiment")
    if any(not 0<=p<=1 for p in priors.values()) or any(y not in (0,1) for y in truth.values()):raise ValueError("Invalid probabilities or labels")
    beliefs=dict(priors);remaining=set(priors);observed=[]
    for _ in range(budget if policy!="prior_only" else 0):
        limits=cutoffs(beliefs,capacity,MISS,ALARM)
        def score(k):
            p=beliefs[k]
            if policy=="decision_voi":return marginal(p,q,(0,1),0,limits[k],MISS,ALARM)
            if policy=="entropy":return entropy(p)
            if policy=="risk":return p
            return random.Random(f"{seed}:order:{k}").random()
        k=min(remaining,key=lambda j:(-round(score(j),12),j))
        # Common random numbers across policies, reveal only the chosen label.
        positive=random.Random(f"{seed}:sensor:{k}").random()<(q if truth[k] else 1-q)
        beliefs[k]=update(beliefs[k],positive,q,q)
        remaining.remove(k);observed.append(k)
    actions=top_k(beliefs,capacity,MISS,ALARM)
    positives=sum(truth.values());tp=sum(truth[k] for k in actions)
    fp=len(actions)-tp;fn=positives-tp
    loss=MISS*fn+ALARM*fp
    oracle=MISS*max(0,positives-capacity)
    return {"loss_per_section":loss/len(truth),"oracle_regret_per_section":(loss-oracle)/len(truth),"brier":statistics.mean((beliefs[k]-truth[k])**2 for k in truth),"inspections":len(observed),"flags":len(actions),"tp":tp,"fp":fp,"fn":fn,"positive_sections":positives},observed

def evaluate(root,out):
    import numpy as np
    from sklearn.model_selection import GroupKFold
    from sklearn.compose import ColumnTransformer
    from sklearn.preprocessing import OneHotEncoder,StandardScaler
    from sklearn.pipeline import make_pipeline
    from sklearn.linear_model import LogisticRegression
    root,out=Path(root),Path(out);out.mkdir(parents=True,exist_ok=False)
    clean={};audit={}
    for year in (2020,2021,2022,2023):
        path=root/f"{year}.csv"
        if year in EXPECTED and sha(path)!=EXPECTED[year]:raise ValueError("Source release changed")
        clean[year],audit[year]=load(path)
    earlier=[];pair_counts={}
    for year in (2020,2021):
        p,m=match(clean[year],clean[year+1]);earlier.extend(p);pair_counts[year]=m
    target,m=match(clean[2022],clean[2023]);pair_counts[2022]=m
    if len(earlier)<100 or len(target)<100:raise ValueError("Too few matched sections")
    def features(x):return [x["pci"],x["dmi"],x["iri"],x["length"],x["pave"],x["func"]]
    H=np.array([features(x) for k,x,z in earlier],dtype=object)
    labels=np.array([int(z["pci"]<THRESHOLD) for k,x,z in earlier]);hg=np.array([k[0] for k,x,z in earlier])
    X=np.array([features(x) for k,x,z in target],dtype=object);groups=np.array([k[0] for k,x,z in target])
    y=np.array([int(z["pci"]<THRESHOLD) for k,x,z in target])
    rows=[];folds=[]
    # Only highway identities and feature rows are used to form folds, not 2023 labels.
    for fold,(_,te) in enumerate(GroupKFold(n_splits=5).split(X,groups=groups)):
        held=set(groups[te]);tr=np.flatnonzero([g not in held for g in hg])
        if len(tr)<100 or len(set(labels[tr]))<2 or set(hg[tr])&held:raise ValueError("Invalid calibration split")
        transformer=ColumnTransformer([("num",StandardScaler(),[0,1,2,3]),("cat",OneHotEncoder(handle_unknown="ignore"),[4,5])])
        model=make_pipeline(transformer,LogisticRegression(C=1.,max_iter=1000,random_state=42))
        model.fit(H[tr],labels[tr]);pred=model.predict_proba(X[te])[:,1]
        priors={str(int(i)):float(p) for i,p in zip(te,pred)}
        truth={str(int(i)):int(y[i]) for i in te}
        capacity=max(1,math.ceil(.1*len(te)))
        folds.append({"fold":fold,"train_transitions":len(tr),"evaluation_sections":len(te),"highways":sorted(held),"review_capacity":capacity,"positives":sum(truth.values())})
        for q in (.8,.95):
            for fraction in (.05,.10):
                budget=math.ceil(fraction*len(te))
                for seed in range(5000,5005):
                    for policy in POLICIES:
                        m,_=simulate(priors,truth,seed,policy,q,budget,capacity)
                        rows.append(dict(fold=fold,quality=q,inspection_fraction=fraction,seed=seed,policy=policy,**m))
    with (out/"metrics.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    summary={}
    metrics=("loss_per_section","oracle_regret_per_section","brier","inspections","flags","tp","fp","fn")
    for q in (.8,.95):
        for fraction in (.05,.10):
            g=[r for r in rows if r["quality"]==q and r["inspection_fraction"]==fraction]
            summary[f"{q}:{fraction}"]={p:{k:statistics.mean(r[k] for r in g if r["policy"]==p) for k in metrics} for p in POLICIES}
    result={"origin":"observed PCI labels with simulated inspection","runs":len(rows),"training_target_years":[2021,2022],"evaluation_target_year":2023,"evaluation_sections":len(target),"training_transitions_total":len(earlier),"source_csv_sha256":{year:sha(root/f"{year}.csv") for year in clean},"pair_counts":pair_counts,"data_quality":audit,"folds":folds,"assumptions":{"pci_threshold":THRESHOLD,"miss_cost":MISS,"false_alarm_cost":ALARM,"review_fraction":.1,"symmetric_sensor_quality":[.8,.95],"inspection_fractions":[.05,.10]},"summary":summary,"limitations":"2023 outcomes previously examined; retrospective chronological and highway holdout. Simulated binary inspections of observed annual labels; no image inference, UAV flight path, repair outcomes or costs in currency. All policies share calibration, sensor assumptions and review cap; prior-only uses no inspection. Fold means are descriptive."}
    (out/"summary.json").write_text(json.dumps(result,indent=2,allow_nan=False));print(json.dumps(result,indent=2));return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",required=True,type=Path);a=p.parse_args()
    root=a.out/"input";retrieve(root)
    history={year:history_csv(url,year,root) for year,url in HISTORY.items()}
    (root/"history-source.json").write_text(json.dumps(history,indent=2))
    evaluate(root,a.out/"evaluation")
