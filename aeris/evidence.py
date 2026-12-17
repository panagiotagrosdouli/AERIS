"""Audit completed experiment artifacts and summarize paired scenario effects.

Six fixed simulation scenarios are the comparison units, not 300 independent
observations. Leave-one-scenario-out ranges are sensitivity summaries, not CIs.
"""
import csv,json,math,statistics
from pathlib import Path
from .benchmark import sha

POLICIES=("active","coverage_active","nearest","fixed","prior_only")
METRICS=("mean_brier","coverage","travel_m")
def read_json(p):return json.loads(Path(p).read_text())
def unique(root,name):
    matches=list(Path(root).rglob(name))
    if len(matches)!=1:raise ValueError("Expected one "+name)
    return matches[0]

def effects(values):
    if len(values)<2 or not all(math.isfinite(x) for x in values):raise ValueError("Need finite scenario effects")
    loo=[statistics.mean(values[:i]+values[i+1:]) for i in range(len(values))]
    return {"mean":statistics.mean(values),"min":min(values),"max":max(values),"negative":sum(x<0 for x in values),"positive":sum(x>0 for x in values),"ties":sum(x==0 for x in values),"leave_one_out_min":min(loo),"leave_one_out_max":max(loo)}

def scenario_evidence(root):
    # The archive has nested per-run manifests, so locate only the top manifest
    # sharing a directory with the aggregate CSV and summary.
    candidates=[p for p in Path(root).rglob("metrics.csv") if (p.parent/"summary.json").is_file() and (p.parent/"manifest.json").is_file()]
    if len(candidates)!=1:raise ValueError("Expected one aggregate scenario table")
    path=candidates[0];m=read_json(path.parent/"manifest.json");s=read_json(path.parent/"summary.json")
    if m["origin"]!="simulation" or m["status"]!="completed" or s["origin"]!="simulation":raise ValueError("Incomplete simulation evidence")
    scenarios=m["scenarios"];seeds=m["sensor_seeds"]
    if len(scenarios)!=6 or len(set(seeds))!=len(seeds) or not seeds:raise ValueError("Invalid scenario design")
    expected={(i,k,p) for i in range(len(scenarios)) for k in seeds for p in POLICIES}
    rows={}
    with path.open(newline="") as f:
        for r in csv.DictReader(f):
            i,k,p=int(r["scenario"]),int(r["seed"]),r["policy"];key=(i,k,p)
            if key not in expected or key in rows:raise ValueError("Unexpected or duplicate policy result")
            if int(r["sumo_seed"])!=scenarios[i]["sumo_seed"] or float(r["period_s"])!=scenarios[i]["departure_period_s"]:raise ValueError("Scenario configuration mismatch")
            vals={a:float(r[a]) for a in METRICS}
            if not all(math.isfinite(x) for x in vals.values()) or not 0<=vals["mean_brier"]<=1 or not 0<=vals["coverage"]<=1 or vals["travel_m"]<0:raise ValueError("Invalid metrics")
            rows[key]=vals
    if set(rows)!=expected or len(rows)!=s["runs"] or s["scenario_count"]!=len(scenarios):raise ValueError("Incomplete policy grid")
    group={}
    for i,cfg in enumerate(scenarios):
        group[i]={p:{a:statistics.mean(rows[i,k,p][a] for k in seeds) for a in METRICS} for p in POLICIES}
    overall={p:{a:statistics.mean(group[i][p][a] for i in group) for a in METRICS} for p in POLICIES}
    for p in POLICIES:
        for a in METRICS:
            if not math.isclose(overall[p][a],s["summary"][p][a]["mean"],rel_tol=1e-9,abs_tol=1e-10):raise ValueError("Summary does not match raw CSV")
    paired={}
    for b in POLICIES:
        if b=="coverage_active":continue
        paired[b]={a:effects([group[i]["coverage_active"][a]-group[i][b][a] for i in group]) for a in METRICS}
    return {"origin":"simulation","runs":len(rows),"scenario_count":len(scenarios),"overall":overall,"per_scenario":[{"index":i,**scenarios[i],"policies":group[i]} for i in group],"paired_coverage_active_minus":paired,"csv_sha256":sha(path),"osm_sha256":m["osm_sha256"],"limitations":"Six fixed demand realizations on one map. Paired effects average sensor seeds within scenario. Leave-one-scenario-out ranges are descriptive sensitivity checks, not confidence intervals. No real-world validation."}

def vision_evidence(rf_root,unet_root):
    rp=unique(rf_root,"metrics.json");up=unique(unet_root,"metrics.json")
    r,u=read_json(rp),read_json(up)
    rm,um=read_json(rp.parent/"manifest.json"),read_json(up.parent/"manifest.json")
    if r["origin"]!="evaluation on original CrackForest annotations" or u["origin"]!=r["origin"]:raise ValueError("Wrong vision origin")
    def ids(rows):
        result={x["id"]:(x["image_sha256"],x["mask_sha256"]) for x in rows}
        if len(result)!=len(rows):raise ValueError("Duplicate image")
        return result
    rt,ut=ids(rm["test"]),ids(um["evaluation"])
    if rt!=ut or len(rt)!=35:raise ValueError("Evaluation images differ")
    train,val=ids(um["train"]),ids(um["validation"])
    if set(train)&set(val) or set(train|val)&set(ut) or train|val!=ids(rm["train"]):raise ValueError("Split mismatch")
    models={k:{"macro_f1":v["macro_image_f1"],"iou":v["micro"]["crack_iou"],"precision":v["micro"]["precision"],"recall":v["micro"]["recall"]} for k,v in r["metrics"].items()}
    models["unet"]={"macro_f1":u["macro_image_f1"],"iou":u["micro"]["crack_iou"],"precision":u["micro"]["precision"],"recall":u["micro"]["recall"]}
    if any(not math.isfinite(x) or not 0<=x<=1 for a in models.values() for x in a.values()):raise ValueError("Invalid vision metric")
    return {"origin":"observed images with human annotations","models":models,"evaluation_images":len(rt),"rf_train_images":len(rm["train"]),"unet_train_images":len(train),"unet_validation_images":len(val),"source":rm["source"],"rf_metrics_sha256":sha(rp),"unet_metrics_sha256":sha(up),"limitations":"Non-commercial research only; same previously examined 35-image development evaluation set; different training sizes. No independent final test or pothole detection. Metrics only; no images or weights."}

def pavement_evidence(root):
    from .ontario_forecast import EXPECTED,errors
    path=unique(root,"metrics.json");m=read_json(path)
    if m["origin"]!="evaluation on observed annual pavement measurements" or {int(k):v for k,v in m["source_sha256"].items()}!=EXPECTED:raise ValueError("Unexpected pavement source")
    predictions=unique(root,"predictions.csv")
    with predictions.open(newline="") as f:rows=list(csv.DictReader(f))
    if len(rows)!=m["data_quality"]["matched"]:raise ValueError("Pavement prediction count mismatch")
    y=[float(r["pci_2023"]) for r in rows]
    if any(not math.isfinite(v) or not 0<=v<=100 for v in y):raise ValueError("Invalid observed PCI")
    for p in m["metrics"]:
        values=[float(r[p]) for r in rows]
        if any(not math.isfinite(v) or not 0<=v<=100 for v in values):raise ValueError("Invalid predicted PCI")
        for k,v in errors(y,values).items():
            if not math.isclose(v,m["metrics"][p][k],abs_tol=1e-8):raise ValueError("Pavement summary mismatch")
    return {"metrics":m,"sha256":sha(path),"predictions_sha256":sha(predictions)}

def decision_evidence(root,traffic_hash,capacity=False):
    path=unique(root,"summary.json");m=read_json(path)
    if m["origin"]!="simulation" or m["calibration_fcd_sha256"]!=traffic_hash:raise ValueError("Decision source mismatch")
    sources=m["evaluation_fcd_sha256"]
    if len(sources)!=6 or len(set(sources))!=6 or traffic_hash in sources:raise ValueError("Invalid evaluation sources")
    with unique(root,"metrics.csv").open(newline="") as f:rows=list(csv.DictReader(f))
    if len(rows)!=m["runs"] or len(rows)!=(360 if capacity else 432):raise ValueError("Decision count mismatch")
    group_key="capacity" if capacity else "miss_cost"
    seen=set()
    for r in rows:
        key=(r["scenario"],r["seed"],r["policy"],r["horizon_steps"],r[group_key])
        if key in seen:raise ValueError("Duplicate decision run")
        seen.add(key)
    for name,policies in m["summary"].items():
        h,k=map(int,name.split(":"))
        for p,metrics in policies.items():
            group=[r for r in rows if int(r["horizon_steps"])==h and float(r[group_key])==k and r["policy"]==p]
            if len(group)!=18:raise ValueError("Incomplete decision group")
            for metric,expected in metrics.items():
                values=[float(r[metric]) for r in group]
                if not all(math.isfinite(v) and v>=0 for v in values) or not math.isclose(statistics.mean(values),expected,abs_tol=1e-8):raise ValueError("Decision summary mismatch")
    return {"metrics":m,"sha256":sha(path)}
