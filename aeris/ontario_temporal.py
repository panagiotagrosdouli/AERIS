"""Strictly earlier-year fitting and held-out-highway PCI evaluation."""
import argparse,csv,json,math,re,statistics,urllib.request
from pathlib import Path
from .ontario_inventory import run as retrieve,BASE
from .ontario_forecast import KEY,FIELDS,EXPECTED,load,match,errors
from .benchmark import sha

HISTORY={2020:BASE+"9910395b-59bf-41cc-9576-561e94ef0253/download/2020_opendata.xls",2021:BASE+"77ea8f01-e83d-49b2-a270-7513c8ceb462/download/2021_opendata.xls"}

def canonical(s):return re.sub(r"[^a-z0-9]","",str(s).lower())

HISTORICAL_HASHES={2020:"4f77644874f65a111c008c051c10ec595db01bcf5b0a4d5444cacfe52d7a44ae",2021:"36af1b79e92f9f3fc3e479aadd72f6fc1002d00ae67433be7125022439b48327"}

# Explicit spelling variant observed in the original 2021 workbook.
HEADER_ALIASES={"pavementssectionfrom":"pavementsectionfrom"}

def header_mapping(row):
    norm=[HEADER_ALIASES.get(canonical(x),canonical(x)) for x in row]
    required=KEY+FIELDS
    if not all(norm.count(canonical(k))==1 for k in required):return None
    return {k:norm.index(canonical(k)) for k in required}

def history_csv(url,year,folder):
    import xlrd
    path=folder/f"{year}.xls"
    with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"AERIS pavement research/1.0"}),timeout=90) as r,path.open("xb") as f:
        size=0
        while chunk:=r.read(1024*1024):
            size+=len(chunk)
            if size>100_000_000:raise ValueError("Historical file too large")
            f.write(chunk)
    if sha(path)!=HISTORICAL_HASHES[year]:raise ValueError("Historical source changed; review release")
    book=xlrd.open_workbook(str(path));options=[]
    audit=[]
    for sheet in book.sheets():
        audit.append({"sheet":sheet.name,"rows":sheet.nrows,"cols":sheet.ncols,"first_rows":[sheet.row_values(i) for i in range(min(5,sheet.nrows))]})
        for i in range(min(10,sheet.nrows)):
            mapping=header_mapping(sheet.row_values(i))
            if mapping:options.append((sheet,i,mapping))
    meta={"url":url,"sha256":sha(path),"bytes":path.stat().st_size,"sheets":audit}
    (folder/f"{year}-schema.json").write_text(json.dumps(meta,indent=2,default=str));print(json.dumps({"year":year,**meta},default=str))
    if len(options)!=1:raise ValueError("Historical workbook lacks one uniquely identifiable official schema")
    sheet,index,mapping=options[0]
    target=folder/f"{year}.csv"
    with target.open("x",newline="",encoding="utf-8") as f:
        w=csv.writer(f);w.writerow(KEY+FIELDS)
        for i in range(index+1,sheet.nrows):
            w.writerow([sheet.cell_value(i,mapping[k]) for k in KEY+FIELDS])
    return {"original_sha256":meta["sha256"],"normalized_csv_sha256":sha(target),"url":url,"sheet":sheet.name,"header_row":index}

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
    clean={};audit={}
    for year in (2020,2021,2022,2023):
        path=root/f"{year}.csv"
        if year in EXPECTED and sha(path)!=EXPECTED[year]:raise ValueError("Source release changed")
        clean[year],audit[year]=load(path)
    earlier=[];pair_counts={}
    for year in (2020,2021):
        p,m=match(clean[year],clean[year+1]);earlier.extend((year,*x) for x in p);pair_counts[year]=m
    target,m=match(clean[2022],clean[2023]);pair_counts[2022]=m
    if len(earlier)<100 or len(target)<100:raise ValueError("Too few exact historical matches")
    def features(x):return [x["pci"],x["dmi"],x["iri"],x["length"],x["pave"],x["func"]]
    X=np.array([features(x) for _,x,z in target],dtype=object)
    y=np.array([z["pci"] for _,x,z in target]);cur=np.array([x["pci"] for _,x,z in target])
    groups=np.array([k[0] for k,x,z in target])
    H=np.array([features(x) for _,k,x,z in earlier],dtype=object)
    delta=np.array([z["pci"]-x["pci"] for _,k,x,z in earlier]);hg=np.array([k[0] for _,k,x,z in earlier])
    preds={"persistence":cur.copy(),"median_change":np.full(len(y),np.nan),"ridge_delta":np.full(len(y),np.nan),"random_forest_delta":np.full(len(y),np.nan)}
    folds=[]
    def transform():return ColumnTransformer([("num",StandardScaler(),[0,1,2,3]),("cat",OneHotEncoder(handle_unknown="ignore"),[4,5])])
    for fold,(_,te) in enumerate(GroupKFold(n_splits=5).split(X,y,groups)):
        held=set(groups[te]);tr=np.flatnonzero([g not in held for g in hg])
        if len(tr)<100 or set(hg[tr])&held:raise ValueError("Inadequate or leaking historical train fold")
        preds["median_change"][te]=np.clip(cur[te]+np.median(delta[tr]),0,100)
        for name,est in (("ridge_delta",Ridge(alpha=10.)),("random_forest_delta",RandomForestRegressor(n_estimators=100,max_depth=8,min_samples_leaf=10,random_state=42,n_jobs=2))):
            model=make_pipeline(transform(),est);model.fit(H[tr],delta[tr]);preds[name][te]=np.clip(cur[te]+model.predict(X[te]),0,100)
        folds.append({"fold":fold,"train_transitions":len(tr),"evaluation_sections":len(te),"held_out_highways":len(held)})
    if any(not np.isfinite(p).all() for p in preds.values()):raise ValueError("Missing predictions")
    truth=y<60;capacity=math.ceil(.1*len(y));metrics={}
    for name,p in preds.items():
        idx=sorted(range(len(y)),key=lambda i:(p[i],i))[:capacity];hits=int(truth[idx].sum())
        metrics[name]={**errors(y,p),"macro_highway_mae":statistics.mean(errors(y[groups==g],p[groups==g])["mae"] for g in set(groups)),"average_precision_low_pci":float(average_precision_score(truth,-p)) if truth.any() else None,"review_recall":hits/int(truth.sum()) if truth.any() else None,"review_precision":hits/capacity}
    with (out/"predictions.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow([*KEY,"pci_2022","pci_2023",*preds])
        for i,(k,x,z) in enumerate(target):w.writerow([*k,float(cur[i]),float(y[i]),*(float(p[i]) for p in preds.values())])
    result={"origin":"evaluation on observed annual pavement measurements","training_target_years":[2021,2022],"evaluation_target_year":2023,"source_csv_sha256":{year:sha(root/f"{year}.csv") for year in clean},"data_quality":audit,"pair_counts":pair_counts,"training_transitions_total":len(earlier),"evaluation_sections":len(y),"highways":len(set(groups)),"folds":folds,"low_pci_threshold_hypothetical":60,"review_capacity":capacity,"metrics":metrics,"limitations":"Strict earlier-year outcome fitting and highway holdout. 2023 development outcomes have already been examined in previous study, so not a pristine prospective test. No treatment histories, exact-match selection bias, possible changes in survey practice. Hypothetical screening only."}
    (out/"metrics.json").write_text(json.dumps(result,indent=2,allow_nan=False));print(json.dumps(result,indent=2));return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",required=True,type=Path);a=p.parse_args()
    root=a.out/"input";retrieve(root)
    history={year:history_csv(url,year,root) for year,url in HISTORY.items()}
    (root/"history-source.json").write_text(json.dumps(history,indent=2))
    evaluate(root,a.out/"evaluation")
