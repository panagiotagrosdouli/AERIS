"""One-hour-ahead traffic forecasts from observed UCI I-94 traffic counts."""
import argparse,csv,gzip,io,json,math,statistics,urllib.request,zipfile
from collections import defaultdict
from datetime import datetime,timedelta,timezone
from pathlib import Path
from .benchmark import sha

SOURCE="https://archive.ics.uci.edu/static/public/492/metro+interstate+traffic+volume.zip"
REFERENCE="https://doi.org/10.24432/C5X60B"

def download(out):
    req=urllib.request.Request(SOURCE,headers={"User-Agent":"AERIS research dataset downloader/0.3"})
    with urllib.request.urlopen(req,timeout=90) as r: payload=r.read(20_000_001)
    if len(payload)>20_000_000: raise ValueError("Unexpected archive size")
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        names=[n for n in z.namelist() if n.lower().endswith((".csv.gz",".csv"))]
        if len(names)!=1: raise ValueError("Expected one CSV in UCI archive")
        with z.open(names[0]) as member:
            stream=gzip.GzipFile(fileobj=member) if names[0].endswith(".gz") else member
            data=stream.read(50_000_001)
    if len(data)>50_000_000: raise ValueError("Unexpected CSV size")
    out.mkdir(parents=True,exist_ok=False)
    (out/"original.zip").write_bytes(payload)
    path=out/"traffic.csv"
    path.write_bytes(data)
    (out/"source.json").write_text(json.dumps({"url":SOURCE,"reference":REFERENCE,"retrieved_at":datetime.now(timezone.utc).isoformat(),"sha256":sha(path),"archive_sha256":sha(out/"original.zip"),"origin":"observed public dataset"},indent=2))
    return path

def samples(path):
    counts=defaultdict(set)
    with Path(path).open(newline="",encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            t=datetime.fromisoformat(r["date_time"])
            n=float(r["traffic_volume"])
            if not math.isfinite(n) or n<0: raise ValueError("Invalid count")
            counts[t].add(n)
    # Duplicate weather rows can repeat the same observation. Drop ambiguous hours.
    series={t:next(iter(v)) for t,v in counts.items() if len(v)==1}
    rows=[]
    for t,y in sorted(series.items()):
        lags=[t-timedelta(hours=h) for h in (1,2,24,168)]
        if not all(x in series for x in lags): continue
        x=[series[k] for k in lags]
        x.extend([math.sin(2*math.pi*t.hour/24),math.cos(2*math.pi*t.hour/24),math.sin(2*math.pi*t.weekday()/7),math.cos(2*math.pi*t.weekday()/7)])
        rows.append((t,x,y))
    return rows,{"unique_hours":len(counts),"ambiguous_hours_dropped":len(counts)-len(series),"usable_samples":len(rows)}

def evaluate(path,out):
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    rows,counts=samples(path)
    if len(rows)<100: raise ValueError("Insufficient valid historical samples")
    cut=int(len(rows)*.8)
    train,test=rows[:cut],rows[cut:]
    model=make_pipeline(StandardScaler(),Ridge(alpha=1.0))
    model.fit([x for _,x,y in train],[y for _,x,y in train])
    pred=[max(0,float(v)) for v in model.predict([x for _,x,y in test])]
    def metric(values):
        errors=[p-y for p,(_,_,y) in zip(values,test)]
        return {"mae_vehicles_per_hour":statistics.mean(abs(e) for e in errors),"rmse_vehicles_per_hour":math.sqrt(statistics.mean(e*e for e in errors))}
    result=dict(origin="evaluation on observed counts",reference=REFERENCE,input_sha256=sha(path),train_samples=len(train),test_samples=len(test),train_last=train[-1][0].isoformat(),test_first=test[0][0].isoformat(),counts=counts,metrics={"ridge":metric(pred),"persistence":metric([x[0] for _,x,_ in test]),"previous_day":metric([x[2] for _,x,_ in test])},limitations="Single Minnesota I-94 station; not Thessaloniki. Rolling one-hour-ahead with observed past counts, chronological holdout, no future weather, fixed hyperparameters.")
    out.mkdir(parents=True,exist_ok=False)
    (out/"metrics.json").write_text(json.dumps(result,indent=2))
    with (out/"predictions.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(["target_time","actual","ridge","persistence","previous_day"])
        for (t,x,y),p in zip(test,pred):w.writerow([t.isoformat(),y,p,x[0],x[2]])
    print(json.dumps(result,indent=2))
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--csv",type=Path,help="Existing UCI CSV; otherwise download official archive")
    a=p.parse_args()
    if a.out.exists(): p.error("Output must be new")
    path=a.csv or download(a.out/"input")
    evaluate(path,a.out/"evaluation")
if __name__=="__main__": main()
