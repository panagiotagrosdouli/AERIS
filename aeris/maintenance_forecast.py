"""Predict next-day pothole service-request workload from observed NYC 311 data.

Reports are not verified defects, repair orders or physical deterioration.
No individual service requests or personal addresses are downloaded.
"""
import argparse,csv,json,math,platform,statistics,time,urllib.parse,urllib.request
from datetime import date,datetime,timedelta,timezone
from pathlib import Path
from .benchmark import sha

SOURCE="https://data.cityofnewyork.us/resource/erm2-nwe9.json"
START=date(2022,1,1)
STOP=date(2026,1,1)
TEST=date(2025,1,1)
QUERY={"$select":"date_trunc_ymd(created_date) AS day, count(*) AS requests","$where":"created_date >= '2022-01-01T00:00:00' AND created_date < '2026-01-01T00:00:00' AND upper(descriptor) like '%POTHOLE%'","$group":"day","$order":"day ASC","$limit":"2000"}

def download(out):
    out.mkdir(parents=True,exist_ok=False)
    url=SOURCE+"?"+urllib.parse.urlencode(QUERY)
    req=urllib.request.Request(url,headers={"User-Agent":"AERIS research/0.5","Accept":"application/json"})
    with urllib.request.urlopen(req,timeout=120) as r: payload=r.read(2_000_001)
    if len(payload)>2_000_000: raise ValueError("Unexpected response size")
    raw=out/"daily_counts.json";raw.write_bytes(payload)
    series(raw)
    (out/"source.json").write_text(json.dumps({"origin":"observed NYC 311 service request records aggregated by local date","url":url,"retrieved_at":datetime.now(timezone.utc).isoformat(),"sha256":sha(raw),"definition":"Count records with descriptor containing POTHOLE, not distinct physical defects or completed repairs."},indent=2))
    return raw

def series(path):
    records=json.loads(Path(path).read_text())
    if not isinstance(records,list) or not records: raise ValueError("No API results")
    if len(records)>=int(QUERY["$limit"]):raise ValueError("Possibly truncated data")
    counts={}
    for r in records:
        day=date.fromisoformat(r["day"][:10])
        val=int(r["requests"])
        if not START<=day<STOP or day in counts or val<0:raise ValueError("Invalid daily aggregation")
        counts[day]=val
    n=(STOP-START).days
    # Guard against substantial gaps; missing grouped rows imply zero matching reports,
    # conditional on the API's historical coverage. Preserve their dates in provenance.
    if len(counts)<.95*n:raise ValueError("Insufficient day coverage; review API/filter")
    missing=[START+timedelta(days=i) for i in range(n) if START+timedelta(days=i) not in counts]
    for d in missing:counts[d]=0
    return counts,[d.isoformat() for d in missing]

def features(counts):
    rows=[]
    for d in sorted(counts):
        lags=[d-timedelta(days=i) for i in range(1,29)]
        if not all(x in counts for x in lags):continue
        y=[counts[x] for x in lags]
        x=[y[0],y[6],y[13],y[27],statistics.mean(y[:7]),statistics.mean(y[:28]),math.sin(2*math.pi*d.weekday()/7),math.cos(2*math.pi*d.weekday()/7),math.sin(2*math.pi*d.timetuple().tm_yday/365.25),math.cos(2*math.pi*d.timetuple().tm_yday/365.25)]
        rows.append((d,x,counts[d]))
    return rows

FEATURES=["lag1","lag7","lag14","lag28","mean7","mean28","weekday_sin","weekday_cos","annual_sin","annual_cos"]

def onnx_export(model,out):
    import numpy as np
    import onnx
    from onnx import helper,TensorProto,numpy_helper
    scale=model.named_steps["standardscaler"]
    ridge=model.named_steps["ridge"]
    weights=np.asarray(ridge.coef_/scale.scale_,dtype=np.float32).reshape(-1,1)
    bias=np.asarray([ridge.intercept_-sum(ridge.coef_*scale.mean_/scale.scale_)],dtype=np.float32)
    init=[numpy_helper.from_array(weights,"weights"),numpy_helper.from_array(bias,"bias"),numpy_helper.from_array(np.array(0,dtype=np.float32),"zero")]
    graph=helper.make_graph([helper.make_node("MatMul",["features","weights"],["linear"]),helper.make_node("Add",["linear","bias"],["raw"]),helper.make_node("Max",["raw","zero"],["forecast"])],"AERIS_daily_requests",[helper.make_tensor_value_info("features",TensorProto.FLOAT,[None,len(FEATURES)])],[helper.make_tensor_value_info("forecast",TensorProto.FLOAT,[None,1])],initializer=init)
    result=helper.make_model(graph,producer_name="AERIS",opset_imports=[helper.make_opsetid("",17)],ir_version=9)
    onnx.checker.check_model(result)
    onnx.save(result,out)

def evaluate(raw,out):
    import numpy as np
    import onnxruntime as ort
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    counts,missing=series(raw)
    rows=features(counts)
    train=[r for r in rows if r[0]<TEST];test=[r for r in rows if r[0]>=TEST]
    if not train or not test:raise ValueError("Missing temporal split")
    model=make_pipeline(StandardScaler(),Ridge(alpha=1.0))
    model.fit([x for _,x,y in train],[y for _,x,y in train])
    X=np.asarray([x for _,x,y in test],dtype=np.float32)
    pred=np.maximum(0,model.predict(X.astype(np.float64)))
    def score(p):
        err=[float(v)-y for v,(_,_,y) in zip(p,test)]
        return {"mae_requests_per_day":statistics.mean(abs(e) for e in err),"rmse_requests_per_day":math.sqrt(statistics.mean(e*e for e in err))}
    out.mkdir(parents=True,exist_ok=False)
    path=out/"maintenance.onnx";onnx_export(model,path)
    opt=ort.SessionOptions();opt.intra_op_num_threads=1;opt.inter_op_num_threads=1
    sess=ort.InferenceSession(str(path),sess_options=opt,providers=["CPUExecutionProvider"])
    yp=sess.run(None,{"features":X})[0].reshape(-1)
    delta=float(np.max(np.abs(yp-pred)))
    if not np.allclose(yp,pred,rtol=1e-5,atol=1e-3):raise RuntimeError(f"ONNX parity failed: {delta}")
    sample=X[:1]
    for _ in range(30):sess.run(None,{"features":sample})
    times=[]
    for _ in range(500):
        t=time.perf_counter_ns();sess.run(None,{"features":sample});times.append((time.perf_counter_ns()-t)/1e6)
    result={"origin":"evaluation on observed public service request counts","source_sha256":sha(raw),"feature_order":FEATURES,"train_days":len(train),"test_days":len(test),"train_last":train[-1][0].isoformat(),"test_first":test[0][0].isoformat(),"missing_grouped_days_treated_as_zero":missing,"metrics":{"ridge":score(pred),"previous_day":score([x[0] for _,x,y in test]),"previous_week":score([x[1] for _,x,y in test])},"onnx":{"max_abs_difference":delta,"model_sha256":sha(path),"model_bytes":path.stat().st_size,"median_single_sample_ms":statistics.median(times),"p95_single_sample_ms":sorted(times)[math.ceil(.95*len(times))-1],"runtime_version":ort.__version__,"platform":platform.platform(),"machine":platform.machine(),"threads":1,"timed_calls":len(times)},"limitations":"NYC reported pothole-related requests, not actual unique road defects or repairs. Rolling one-day-ahead using observed prior counts, fixed chronological 2025 holdout, no future covariates. ONNX CPU latency excludes feature extraction; not a Jetson or drone benchmark."}
    with (out/"predictions.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(["date","observed_requests","ridge","previous_day","previous_week"])
        for (d,x,y),p in zip(test,pred):w.writerow([d.isoformat(),y,float(p),x[0],x[1]])
    (out/"metrics.json").write_text(json.dumps(result,indent=2,allow_nan=False))
    print(json.dumps(result,indent=2));return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",required=True,type=Path);p.add_argument("--json",type=Path)
    a=p.parse_args()
    if a.out.exists():p.error("Output must be new")
    raw=a.json or download(a.out/"input")
    evaluate(raw,a.out/"evaluation")
if __name__=="__main__":main()
