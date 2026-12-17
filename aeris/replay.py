"""Build a self-contained research dashboard from actual experiment artifacts."""
import argparse,csv,json,math,xml.etree.ElementTree as ET
from pathlib import Path
from .benchmark import sha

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
    for edge in ET.parse(net).getroot().findall("edge"):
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
    return dict(metrics=metrics,manifest=manifest,lanes=lanes,frames=frames,sha256=sha(fcd))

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

def build(traffic_root,forecast_root,out,flight_root=None):
    data=dict(traffic=traffic(traffic_root),forecast=forecast(forecast_root),flight=flight(flight_root) if flight_root else None)
    if data["flight"] and data["flight"]["manifest"]["osm_sha256"]!=data["traffic"]["manifest"]["osm_sha256"]:
        raise ValueError("Flight and traffic use different OSM extracts")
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
    a=p.parse_args()
    print(build(a.traffic,a.forecast,a.out,a.flight))
if __name__=="__main__":main()
