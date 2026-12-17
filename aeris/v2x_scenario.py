"""Evaluate idealized V2I/V2V geometric connectivity on actual SUMO output.
No wireless protocol, radio propagation or message delivery is simulated.
"""
import argparse,csv,json,math,statistics,xml.etree.ElementTree as ET
from pathlib import Path
from .benchmark import sha
from .replay import unique,load_json

def analyze(root,ranges):
    path=unique(Path(root),"trajectories.xml")
    manifest=load_json(path.parent/"manifest.json")
    if manifest["status"]!="completed": raise ValueError("SUMO run incomplete")
    if not ranges or any(not math.isfinite(r) or r<=0 for r in ranges):raise ValueError("Positive finite ranges required")
    net=ET.parse(path.parent/"network.net.xml").getroot()
    candidates=sorted((j.attrib["id"],float(j.attrib["x"]),float(j.attrib["y"])) for j in net.findall("junction") if j.get("type")=="traffic_light")
    if not candidates: raise ValueError("No traffic-light junctions in network")
    # Explicit idealized placement at every traffic-light junction.
    stats={r:dict(vehicle_samples=0,rsu_reachable=0,peer_reachable=0,frames=0,peer_links=0) for r in ranges}
    rows=[]
    for _,step in ET.iterparse(path,events=("end",)):
        if step.tag!="timestep":continue
        pos=[(float(v.attrib["x"]),float(v.attrib["y"])) for v in step.findall("vehicle")]
        d_rsu=[min(math.hypot(x-a,y-b) for _,a,b in candidates) for x,y in pos]
        links=[(i,j,math.dist(pos[i],pos[j])) for i in range(len(pos)) for j in range(i+1,len(pos))]
        for r,s in stats.items():
            peers=set()
            near_links=[(i,j) for i,j,d in links if d<=r]
            for i,j in near_links:peers.update((i,j))
            n=sum(d<=r for d in d_rsu)
            s["vehicle_samples"]+=len(pos);s["rsu_reachable"]+=n;s["peer_reachable"]+=len(peers);s["frames"]+=1;s["peer_links"]+=len(near_links)
            rows.append({"time_s":float(step.attrib["time"]),"range_m":r,"vehicles":len(pos),"v2i_reachable":n,"v2v_reachable":len(peers),"v2v_links":len(near_links)})
        step.clear()
    result=[]
    for r,s in stats.items():
        total=s["vehicle_samples"]
        if not total:raise ValueError("No vehicle samples")
        result.append(dict(range_m=r,**s,v2i_geometric_fraction=s["rsu_reachable"]/total,v2v_geometric_fraction=s["peer_reachable"]/total))
    return {"origin":"simulation","model":"distance-only connectivity upper-bound proxy","rsu_placement":"hypothetical at SUMO traffic-light junctions","rsu_count":len(candidates),"rsus":candidates,"source_fcd_sha256":sha(path),"metrics":result,"limitations":"No packet transmission, latency, interference, occlusion, protocol or radio model; no real roadside units asserted."},rows

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--traffic",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--ranges",type=float,nargs="+",default=[50,100,200])
    a=p.parse_args()
    result,rows=analyze(a.traffic,a.ranges)
    a.out.mkdir(parents=True,exist_ok=False)
    (a.out/"metrics.json").write_text(json.dumps(result,indent=2))
    with (a.out/"series.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    print(json.dumps({k:v for k,v in result.items() if k!="rsus"},indent=2))
if __name__=="__main__":main()
