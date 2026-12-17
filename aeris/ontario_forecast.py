"""Observed Ontario 2022-to-2023 PCI comparison on strictly matched sections.

Retrospective highway-group holdout, not prospective validation: the fitting
folds use 2023 outcomes on other highways. No maintenance history is supplied.
"""
import argparse,csv,json,math,statistics
from collections import Counter
from decimal import Decimal,InvalidOperation
from pathlib import Path
from .ontario_inventory import run as retrieve
from .benchmark import sha

KEY=("Highway","DIR","FROM_Distance","TO_Distance","Pavement_Section_From","Pavement_Section_To")
FIELDS=("PCI","DMI","IRI","Pave_Type","FUNC_CLASS")
EXPECTED={2022:"12b1afe5f51eb94a1c7087241cccd92013d8c8838b61c92a7ebe00a0a4b90344",2023:"db3688f03d5097db09d9b950f2b8d698ea71ff3f570aa2d5358fdf05dcf021d8"}

def normalize(text):return " ".join(text.strip().upper().split())

def load(path):
    raw=Path(path).read_bytes()
    try:txt=raw.decode("utf-8-sig")
    except UnicodeDecodeError:txt=raw.decode("cp1252")
    import io
    reader=csv.DictReader(io.StringIO(txt))
    if not reader.fieldnames:raise ValueError("Missing header")
    reader.fieldnames=[h.strip() for h in reader.fieldnames]
    if len(set(reader.fieldnames))!=len(reader.fieldnames) or not set(KEY+FIELDS)<=set(reader.fieldnames):raise ValueError("Unexpected official schema")
    rows={};duplicates=set();counts=Counter()
    for r in reader:
        if not any(r.values()):continue
        counts["rows"]+=1
        try:
            k=tuple(Decimal(r[f].strip()).normalize() if f in ("FROM_Distance","TO_Distance") else normalize(r[f]) for f in KEY)
            if any(not x for x in (k[0],k[1],k[4],k[5])) or not k[2].is_finite() or not k[3].is_finite() or k[2]<0 or k[3]<=k[2]:raise ValueError("Invalid key")
        except (ValueError,TypeError,AttributeError,InvalidOperation):
            counts["invalid_key"]+=1;continue
        if k in rows or k in duplicates:
            duplicates.add(k);rows.pop(k,None);counts["duplicate_rows_after_first"]+=1;continue
        # Reserve the key before checking values to reject ambiguous duplicates.
        rows[k]=None
        try:
            pci,dmi,iri=map(lambda f:float(r[f]),("PCI","DMI","IRI"))
            pave,func=normalize(r["Pave_Type"]),normalize(r["FUNC_CLASS"])
            if not all(math.isfinite(x) for x in (pci,dmi,iri)) or not 0<=pci<=100 or not 0<=dmi<=10 or iri<=0 or not pave or not func:raise ValueError("Invalid measurements")
            rows[k]={"pci":pci,"dmi":dmi,"iri":iri,"pave":pave,"func":func,"length":float(k[3]-k[2])}
        except (ValueError,TypeError,AttributeError):
            counts["invalid_measurement"]+=1
    counts["ambiguous_keys"]=len(duplicates)
    clean={k:v for k,v in rows.items() if v is not None}
    counts["usable_unique_sections"]=len(clean)
    return clean,dict(counts)

def match(a,b):
    keys=sorted(set(a)&set(b))
    matched=[(k,a[k],b[k]) for k in keys]
    return matched,{"matched":len(keys),"only_2022":len(set(a)-set(b)),"only_2023":len(set(b)-set(a)),"pavement_type_changed":sum(x["pave"]!=y["pave"] for _,x,y in matched)}

def errors(y,p):
    return {"mae":statistics.mean(abs(a-b) for a,b in zip(y,p)),"rmse":math.sqrt(statistics.mean((a-b)**2 for a,b in zip(y,p))),"mean_error":statistics.mean(b-a for a,b in zip(y,p))}

def evaluate(root,out):
    import numpy as np
    from sklearn.model_selection import GroupKFold
    from sklearn.compose import ColumnTransformer
    from sklearn.preprocessing import OneHotEncoder,StandardScaler
    from sklearn.pipeline import make_pipeline
    from sklearn.linear_model import Ridge
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.metrics import average_precision_score
    root,out=Path(root),Path(out);out.mkdir(parents=True,exist_ok=False)
    hashes={year:sha(root/f"{year}.csv") for year in EXPECTED}
    if hashes!=EXPECTED:raise ValueError("Source changed from audited files; review new release")
    a,qa=load(root/"2022.csv");b,qb=load(root/"2023.csv")
    pairs,m=match(a,b)
    if len(pairs)<100:raise ValueError("Insufficient exact matched sections")
    # Keep improvements and pavement type changes; these may reflect repairs.
    group=np.array([k[0] for k,x,z in pairs])
    if len(set(group))<5:raise ValueError("Insufficient highways for group holdout")
    X=np.array([[x["pci"],x["dmi"],x["iri"],x["length"],x["pave"],x["func"]] for k,x,z in pairs],dtype=object)
    y=np.array([z["pci"] for k,x,z in pairs])
    current=np.array([x["pci"] for k,x,z in pairs])
    preds={"persistence":current.copy(),"ridge":np.full(len(y),np.nan),"random_forest":np.full(len(y),np.nan)}
    folds=np.full(len(y),-1);split=[]
    def transform():
        return ColumnTransformer([("numeric",StandardScaler(),[0,1,2,3]),("category",OneHotEncoder(handle_unknown="ignore"),[4,5])])
    for fold,(tr,te) in enumerate(GroupKFold(n_splits=5).split(X,y,group)):
        if set(group[tr])&set(group[te]):raise ValueError("Highway leakage")
        folds[te]=fold
        split.append({"fold":fold,"train_sections":len(tr),"evaluation_sections":len(te),"evaluation_highways":sorted(set(group[te]))})
        for name,est in (("ridge",Ridge(alpha=10.)),("random_forest",RandomForestRegressor(n_estimators=100,max_depth=8,min_samples_leaf=10,random_state=42,n_jobs=2))):
            model=make_pipeline(transform(),est);model.fit(X[tr],y[tr]);preds[name][te]=np.clip(model.predict(X[te]),0,100)
    if (folds<0).any() or any(not np.isfinite(v).all() for v in preds.values()):raise ValueError("Missing held-out predictions")
    # A hypothetical screening threshold, not official intervention criteria.
    threshold=60.;truth=y<threshold
    metrics={}
    for name,p in preds.items():
        by_highway=[errors(y[group==g],p[group==g])["mae"] for g in sorted(set(group))]
        metrics[name]={**errors(y,p),"macro_highway_mae":statistics.mean(by_highway),"average_precision_low_pci":float(average_precision_score(truth,-p)) if truth.any() else None}
        # Retrospective limited review list, not physical maintenance execution.
        k=max(1,math.ceil(.1*len(y)));idx=sorted(range(len(y)),key=lambda i:(p[i],i))[:k]
        hit=int(truth[idx].sum());metrics[name].update(review_capacity=k,low_pci_in_review=hit,review_precision=hit/k,review_recall=hit/int(truth.sum()) if truth.any() else None)
    with (out/"predictions.csv").open("w",newline="") as f:
        writer=csv.writer(f);writer.writerow([*KEY,"fold","pci_2022","pci_2023",*preds])
        for i,(k,x,z) in enumerate(pairs):writer.writerow([*k,int(folds[i]),float(current[i]),float(y[i]),*(float(p[i]) for p in preds.values())])
    result={"origin":"evaluation on observed annual pavement measurements","source_sha256":hashes,"data_quality":{"2022":qa,"2023":qb,**m},"highway_count":len(set(group)),"folds":split,"low_pci_threshold_hypothetical":threshold,"low_pci_sections":int(truth.sum()),"pci_improved":int((y>current).sum()),"pci_worsened":int((y<current).sum()),"metrics":metrics,"limitations":"Exact highway, direction, chainage endpoints and normalized location labels, not authoritative persistent segment IDs. Selection excludes unmatched/ambiguous/invalid records. Training uses 2023 outcomes on other highways; retrospective spatial holdout, not prospective temporal holdout. No maintenance history or untreated deterioration inference. Review threshold 60 and capacity 10% are hypothetical, not official repair criteria. No real UAV inspection or financial savings."}
    (out/"metrics.json").write_text(json.dumps(result,indent=2,allow_nan=False));print(json.dumps(result,indent=2));return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",required=True,type=Path);a=p.parse_args()
    retrieve(a.out/"input");evaluate(a.out/"input",a.out/"evaluation")
