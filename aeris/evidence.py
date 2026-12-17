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

def temporal_evidence(root,reference):
    from .ontario_forecast import EXPECTED,KEY,errors
    path=unique(root,"metrics.json");m=read_json(path)
    hashes={int(k):v for k,v in m["source_csv_sha256"].items()}
    if m["origin"]!="evaluation on observed annual pavement measurements" or m["training_target_years"]!=[2021,2022] or m["evaluation_target_year"]!=2023 or set(hashes)!={2020,2021,2022,2023} or any(hashes[k]!=v for k,v in EXPECTED.items()):
        raise ValueError("Invalid temporal source")
    source=read_json(unique(root,"history-source.json"))
    from .ontario_temporal import HISTORICAL_HASHES
    if any(source[str(k)]["original_sha256"]!=v or source[str(k)]["normalized_csv_sha256"]!=hashes[k] for k,v in HISTORICAL_HASHES.items()):raise ValueError("Historical provenance mismatch")
    pred=unique(root,"predictions.csv")
    with pred.open(newline="") as f:rows=list(csv.DictReader(f))
    with unique(reference,"predictions.csv").open(newline="") as f:old=list(csv.DictReader(f))
    def identity(r):return tuple(r[k] for k in KEY)
    def labels(data):
        result={identity(r):(float(r["pci_2022"]),float(r["pci_2023"])) for r in data}
        if len(result)!=len(data):raise ValueError("Duplicate matched sections")
        return result
    if len(rows)!=m["evaluation_sections"] or labels(rows)!=labels(old):raise ValueError("Temporal evaluation labels differ from observed baseline")
    y=[float(r["pci_2023"]) for r in rows]
    if set(m["metrics"])!={"persistence","median_change","ridge_delta","random_forest_delta"}:raise ValueError("Unexpected temporal models")
    for policy,summary in m["metrics"].items():
        p=[float(r[policy]) for r in rows]
        if any(not math.isfinite(v) or not 0<=v<=100 for v in p):raise ValueError("Invalid PCI prediction")
        for key,value in errors(y,p).items():
            if not math.isclose(value,summary[key],abs_tol=1e-8):raise ValueError("Temporal metric mismatch")
    return {"metrics":m,"sha256":sha(path),"predictions_sha256":sha(pred)}

PAVEMENT_POLICIES=("decision_voi","entropy","risk","random","prior_only")
PAVEMENT_METRICS=("loss_per_section","oracle_regret_per_section","brier","inspections","flags","tp","fp","fn")

def pavement_voi_evidence(root,temporal):
    path=unique(root,"summary.json");m=read_json(path)
    t=temporal["metrics"]
    if m["origin"]!="observed PCI labels with simulated inspection" or m["source_csv_sha256"]!=t["source_csv_sha256"] or m["evaluation_sections"]!=t["evaluation_sections"] or m["training_transitions_total"]!=t["training_transitions_total"] or m["training_target_years"]!=[2021,2022] or m["evaluation_target_year"]!=2023:raise ValueError("VoI source mismatch")
    folds={f["fold"]:f for f in m["folds"]}
    if set(folds)!=set(range(5)) or sum(f["evaluation_sections"] for f in folds.values())!=m["evaluation_sections"]:raise ValueError("Invalid folds")
    all_highways=[h for f in folds.values() for h in f["highways"]]
    if len(set(all_highways))!=len(all_highways) or len(all_highways)!=t["highways"]:raise ValueError("Overlapping highway folds")
    expected={(i,q,b,s,p) for i in folds for q in (.8,.95) for b in (.05,.1) for s in range(5000,5005) for p in PAVEMENT_POLICIES}
    rows={};csv_path=unique(root,"metrics.csv")
    with csv_path.open(newline="") as f:
        for r in csv.DictReader(f):
            i,q,b,s,p=int(r["fold"]),float(r["quality"]),float(r["inspection_fraction"]),int(r["seed"]),r["policy"]
            key=(i,q,b,s,p)
            if key not in expected or key in rows:raise ValueError("Unexpected/duplicate VoI result")
            n=folds[i]["evaluation_sections"];positive=folds[i]["positives"];cap=folds[i]["review_capacity"]
            v={k:float(r[k]) for k in PAVEMENT_METRICS}
            if not all(math.isfinite(x) and x>=0 for x in v.values()) or v["brier"]>1 or int(r["positive_sections"])!=positive:raise ValueError("Invalid metrics")
            if any(not v[k].is_integer() for k in ("inspections","flags","tp","fp","fn")) or v["flags"]>cap or v["tp"]+v["fp"]!=v["flags"] or v["tp"]+v["fn"]!=positive or v["fp"]>n-positive or cap!=math.ceil(.1*n) or v["inspections"]!=(0 if p=="prior_only" else math.ceil(b*n)):raise ValueError("Inspection/decision constraints violated")
            loss=(5*v["fn"]+v["fp"])/n
            oracle=5*max(0,positive-cap)/n
            if not math.isclose(v["loss_per_section"],loss,abs_tol=1e-9) or not math.isclose(v["oracle_regret_per_section"],loss-oracle,abs_tol=1e-9):raise ValueError("Decision loss mismatch")
            rows[key]=v
    if set(rows)!=expected or len(rows)!=m["runs"]:raise ValueError("Incomplete VoI grid")
    comparisons={}
    for q in (.8,.95):
        for b in (.05,.1):
            key=f"{q}:{b}"
            for p in PAVEMENT_POLICIES:
                for k in PAVEMENT_METRICS:
                    v=statistics.mean(rows[i,q,b,s,p][k] for i in folds for s in range(5000,5005))
                    if not math.isclose(v,m["summary"][key][p][k],abs_tol=1e-9):raise ValueError("VoI aggregate mismatch")
            comparisons[key]={}
            for p in PAVEMENT_POLICIES[1:]:
                d=[statistics.mean(rows[i,q,b,s,"decision_voi"]["loss_per_section"]-rows[i,q,b,s,p]["loss_per_section"] for s in range(5000,5005)) for i in sorted(folds)]
                comparisons[key][p]={**effects(d),"fold_differences":d}
    return {"metrics":m,"paired_loss":comparisons,"sha256":sha(path),"csv_sha256":sha(csv_path),"comparison_limitation":"Five overlapping training folds; paired descriptive fold means and leave-one-fold-out sensitivity, not independent samples or inferential confidence intervals."}

def resource_evidence(root,traffic_hash,adaptive=False):
    """Audit the complete fixed-design grid and recompute paired scenario means."""
    path=unique(root,"summary.json");m=read_json(path)
    sources=m["evaluation_fcd_sha256"]
    if m["origin"]!="simulation" or m["calibration_fcd_sha256"]!=traffic_hash or m["scenario_count"]!=6 or len(sources)!=6 or len(set(sources))!=6 or traffic_hash in sources:raise ValueError("Invalid resource sources")
    policies=("cooperative_voi","independent_voi","cooperative_entropy","prior_only")
    if adaptive:policies=("adaptive_voi",)+policies
    seeds=range(7000,7003) if adaptive else range(6000,6003)
    expected={(i,e,c,s,p) for i in range(6) for e in (64000,70000) for c in (2,6) for s in seeds for p in policies}
    metrics=("loss","oracle_regret","brier","coverage","energy_j","travel_m","attempted","delivered","duplicate_attempts")
    csv_path=unique(root,"metrics.csv");rows={}
    with csv_path.open(newline="") as f:
        for r in csv.DictReader(f):
            i,e,c,s,p=int(r["scenario"]),float(r["energy_budget_j"]),int(r["packet_cap"]),int(r["seed"]),r["policy"]
            key=(i,e,c,s,p)
            if key not in expected or key in rows:raise ValueError("Invalid resource run")
            v={k:float(r[k]) for k in metrics}
            if not all(math.isfinite(x) and x>=0 for x in v.values()) or max(v["brier"],v["coverage"])>1 or v["energy_j"]>2*e+1e-6 or v["delivered"]>v["attempted"] or v["duplicate_attempts"]>v["attempted"] or v["attempted"]>56*c or v["travel_m"]>56*60+1e-6 or v["oracle_regret"]>v["loss"]+1e-9:raise ValueError("Resource constraint violation")
            if any(not v[k].is_integer() for k in ("attempted","delivered","duplicate_attempts")):raise ValueError("Invalid packet counts")
            if p.startswith("cooperative") and v["duplicate_attempts"]!=0:raise ValueError("Duplicate reservation")
            if p=="prior_only" and any(v[k] for k in ("energy_j","travel_m","attempted","delivered","duplicate_attempts","coverage")):raise ValueError("Prior-only used resources")
            rows[key]=v
    if set(rows)!=expected or len(rows)!=m["runs"]:raise ValueError("Incomplete resource grid")
    paired={};candidate="adaptive_voi" if adaptive else "cooperative_voi"
    for e in (64000,70000):
        for c in (2,6):
            key=f"{e}:{c}"
            if set(m["summary"][key])!=set(policies):raise ValueError("Policy mismatch")
            for p in policies:
                for k in metrics:
                    v=statistics.mean(rows[i,e,c,s,p][k] for i in range(6) for s in seeds)
                    if not math.isclose(v,m["summary"][key][p][k],abs_tol=1e-8):raise ValueError("Resource summary mismatch")
            paired[key]={p:{k:effects([statistics.mean(rows[i,e,c,s,candidate][k]-rows[i,e,c,s,p][k] for s in seeds) for i in range(6)]) for k in ("loss","energy_j","travel_m")} for p in policies if p!=candidate}
    return {"metrics":m,"candidate":candidate,"paired":paired,"sha256":sha(path),"csv_sha256":sha(csv_path),"comparison_limitation":"Six previously studied demand scenarios; paired means across sensor seeds, descriptive sensitivity only. Energy and radio assumptions, not physical measurements."}
