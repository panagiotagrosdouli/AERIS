"""Build a self-contained research dashboard from actual experiment artifacts."""
import argparse,csv,json,math,re,xml.etree.ElementTree as ET
from pathlib import Path
from .benchmark import sha
from .pareto import analyze as pareto_analysis
from .geospatial import aligned_flight
from .synchronized import synchronized
from .evidence import scenario_evidence,vision_evidence,pavement_evidence,decision_evidence,temporal_evidence,pavement_voi_evidence,resource_evidence

def load_json(p): return json.loads(p.read_text(encoding="utf-8"))

def unique(root,name):
    matches=list(root.rglob(name))
    if len(matches)!=1: raise ValueError(f"Expected exactly one {name} in {root}; got {len(matches)}")
    return matches[0]

def traffic(root):
    root=Path(root)
    fcd=unique(root,"trajectories.xml")
    folder=fcd.parent
    net=folder/"network.net.xml"
    metrics=load_json(folder/"metrics.json")
    manifest=load_json(folder/"manifest.json")
    if manifest["status"]!="completed" or metrics["origin"]!="simulation": raise ValueError("Incomplete SUMO run")
    lanes=[]
    network=ET.parse(net).getroot()
    location=network.find("location")
    for edge in network.findall("edge"):
        if edge.get("function")=="internal": continue
        for lane in edge.findall("lane"):
            points=[list(map(float,p.split(",")[:2])) for p in lane.get("shape","").split()]
            if len(points)>1: lanes.append(points)
    frames=[]
    for _,node in ET.iterparse(fcd,events=("end",)):
        if node.tag=="timestep":
            frames.append([float(node.attrib["time"]),[[v.attrib["id"],float(v.attrib["x"]),float(v.attrib["y"]),float(v.attrib["speed"])] for v in node.findall("vehicle")]])
            node.clear()
    if not lanes or not frames or not any(frame[1] for frame in frames): raise ValueError("No recorded road or trajectory data")
    if len(frames)>5000: raise ValueError("Replay too large; provide shorter run")
    return dict(metrics=metrics,manifest=manifest,lanes=lanes,frames=frames,sha256=sha(fcd),location=dict(location.attrib) if location is not None else None)

def forecast(root):
    path=unique(Path(root),"predictions.csv")
    metrics=load_json(path.parent/"metrics.json")
    if metrics["origin"]!="evaluation on observed counts": raise ValueError("Invalid forecast origin")
    with path.open(newline="") as f: rows=list(csv.DictReader(f))
    if len(rows)!=metrics["test_samples"]: raise ValueError("Prediction count mismatch")
    series=[[r["target_time"],float(r["actual"]),float(r["ridge"]),float(r["persistence"]),float(r["previous_day"])] for r in rows[-168:]]
    return dict(metrics=metrics,series=series,sha256=sha(path),window="Last 168 evaluated samples (not necessarily consecutive hours)")

def flight(root):
    path=unique(Path(root),"trajectory.csv")
    m=load_json(path.parent/"manifest.json")
    metrics=load_json(path.parent/"metrics.json")
    if m["status"]!="completed" or not metrics["completed"]: raise ValueError("Incomplete physics run")
    with path.open(newline="") as f:
        frames=[[float(r[k]) for k in ("sim_time_s","east_m","north_m","up_m","vx","vy","vz","thrust_n","target_index")] for r in csv.DictReader(f)]
    if not frames: raise ValueError("No physics samples")
    return dict(manifest=m,metrics=metrics,frames=frames,sha256=sha(path))

def reconstruction_summary(root):
    path=unique(Path(root),"metrics.json")
    m=load_json(path)
    if m["origin"]!="photogrammetry from real photographs":raise ValueError("Invalid COLMAP origin")
    models=[]
    for model in m["models"]:
        values={}
        for label,key in (("Registered images","registered_images"),("Points","points"),("Observations","observations"),("Mean track length","mean_track_length"),("Mean reprojection error","reprojection_error_px")):
            matches=re.findall(r"(?m)"+re.escape(label)+r":\s*([0-9]+(?:\.[0-9]+)?)",model["text"])
            if len(matches)!=1:raise ValueError("Missing or ambiguous COLMAP metric: "+label)
            values[key]=float(matches[0]) if key.startswith("mean") or key.endswith("_px") else int(matches[0])
        if not 0<values["registered_images"]<=m["input_images"] or values["points"]<=0:raise ValueError("Invalid reconstruction result")
        models.append(values)
    if not models:raise ValueError("No reconstructed models")
    source=load_json(unique(Path(root),"source.json"))
    manifest=load_json(unique(Path(root),"manifest.json"))
    if manifest["status"]!="completed":raise ValueError("Incomplete COLMAP run")
    return {"metrics":{"input_images":m["input_images"],"models":models},"source":source,"sha256":sha(path)}

def telemetry_summary(root):
    path=unique(Path(root),"metrics.json")
    m=load_json(path)
    if m["origin"]!="sitl" or m["completed"] is not True:raise ValueError("Incomplete SITL telemetry")
    counts=m["counts"]
    if not m.get("px4_sources") or counts.get("HEARTBEAT",0)<3 or counts.get("ATTITUDE",0)<20 or counts.get("LOCAL_POSITION_NED",0)<3:raise ValueError("Insufficient simulator telemetry")
    return {"metrics":{"counts":counts,"total_messages":sum(counts.values()),"wall_duration_s":m["wall_duration_s"],"limitations":m["limitations"]},"sha256":sha(path)}

def additional(traffic_data,connectivity_root=None,active_root=None,maintenance_root=None,colmap_root=None,px4_root=None):
    data={}
    for name,root,filename in (("connectivity",connectivity_root,"metrics.json"),("active",active_root,"summary.json")):
        if root is None:continue
        path=unique(Path(root),filename)
        m=load_json(path)
        source=m if name=="connectivity" else load_json(path.parent/"manifest.json")
        if m["origin"]!="simulation" or source["source_fcd_sha256"]!=traffic_data["sha256"]:
            raise ValueError(f"{name} does not match archived SUMO output")
        data[name]={"metrics":m,"manifest":source,"sha256":sha(path)}
    if maintenance_root is not None:
        path=unique(Path(maintenance_root),"metrics.json")
        m=load_json(path)
        if m["origin"]!="evaluation on observed public service request counts":raise ValueError("Invalid maintenance origin")
        with (path.parent/"predictions.csv").open(newline="") as f: rows=list(csv.DictReader(f))
        if len(rows)!=m["test_days"]:raise ValueError("Maintenance prediction count mismatch")
        data["maintenance"]={"metrics":m,"series":[[r["date"],float(r["observed_requests"]),float(r["ridge"])] for r in rows],"sha256":sha(path)}
    if colmap_root is not None:data["colmap"]=reconstruction_summary(colmap_root)
    if px4_root is not None:data["px4"]=telemetry_summary(px4_root)
    return data

def build(traffic_root,forecast_root,out,flight_root=None,connectivity_root=None,active_root=None,maintenance_root=None,colmap_root=None,px4_root=None,dynamic_root=None,validation_root=None,rf_root=None,unet_root=None,pavement_root=None,decision_root=None,capacity_root=None,temporal_root=None,pavement_voi_root=None,resources_root=None,adaptive_root=None):
    data=dict(traffic=traffic(traffic_root),forecast=forecast(forecast_root),flight=flight(flight_root) if flight_root else None)
    if data["flight"] and data["flight"]["manifest"]["osm_sha256"]!=data["traffic"]["manifest"]["osm_sha256"]:
        raise ValueError("Flight and traffic use different OSM extracts")
    data["aligned_flight"]=aligned_flight(data["traffic"],data["flight"]) if data["flight"] else None
    data["additional"]=additional(data["traffic"],connectivity_root,active_root,maintenance_root,colmap_root,px4_root)
    data["synchronized"]=synchronized(data["traffic"],dynamic_root) if dynamic_root else None
    if validation_root:
        v=scenario_evidence(validation_root)
        if v["osm_sha256"]!=data["traffic"]["manifest"]["osm_sha256"]:raise ValueError("Validation OSM source mismatch")
        data["additional"]["validation"]=v
    if bool(rf_root)!=bool(unet_root):raise ValueError("Both vision artifacts are required")
    if rf_root:data["additional"]["vision"]=vision_evidence(rf_root,unet_root)
    if pavement_root:data["additional"]["pavement"]=pavement_evidence(pavement_root)
    if decision_root:data["additional"]["decision"]=decision_evidence(decision_root,data["traffic"]["sha256"])
    if capacity_root:data["additional"]["capacity"]=decision_evidence(capacity_root,data["traffic"]["sha256"],True)
    if temporal_root:
        if not pavement_root:raise ValueError("Temporal audit requires previous observed baseline")
        data["additional"]["temporal"]=temporal_evidence(temporal_root,pavement_root)
    if pavement_voi_root:
        if not temporal_root:raise ValueError("VoI audit requires temporal evidence")
        data["additional"]["pavement_voi"]=pavement_voi_evidence(pavement_voi_root,data["additional"]["temporal"])
    if resources_root:data["additional"]["resources"]=resource_evidence(resources_root,data["traffic"]["sha256"])
    if adaptive_root:
        data["additional"]["adaptive"]=resource_evidence(adaptive_root,data["traffic"]["sha256"],True)
        data["additional"]["pareto"]=pareto_analysis(adaptive_root,data["traffic"]["sha256"])
    template=(Path(__file__).parent/"replay.html").read_text(encoding="utf-8")
    payload=json.dumps(data,ensure_ascii=True,allow_nan=False).replace("<","\\u003c")
    out=Path(out)
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open("x",encoding="utf-8") as f: f.write(template.replace("__AERIS_PAYLOAD__",payload))
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("traffic","forecast","out"):p.add_argument("--"+k,required=True,type=Path)
    p.add_argument("--flight",type=Path)
    for k in ("connectivity","active","maintenance","colmap","px4","dynamic","validation","rf","unet","pavement","decision","capacity","temporal","pavement-voi","resources","adaptive"):p.add_argument("--"+k,type=Path)
    a=p.parse_args()
    print(build(a.traffic,a.forecast,a.out,a.flight,a.connectivity,a.active,a.maintenance,a.colmap,a.px4,a.dynamic,a.validation,a.rf,a.unet,a.pavement,a.decision,a.capacity,a.temporal,a.pavement_voi,a.resources,a.adaptive))
if __name__=="__main__":main()
