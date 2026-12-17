"""Compare inspection policies on fixed snapshots of actual SUMO simulation output.

The label is proximity to a stopped simulated vehicle, not a physical road defect,
a traffic incident, or a sensor measurement. Positions are SUMO local meters.
"""
import argparse,csv,json,math,statistics,xml.etree.ElementTree as ET
from pathlib import Path
from .benchmark import simulate,sha
from .replay import unique,load_json

POLICIES=("active","nearest","fixed")

def snapshots(root,times,radius):
    fcd=unique(Path(root),"trajectories.xml")
    manifest=load_json(fcd.parent/"manifest.json")
    if manifest["status"]!="completed":raise ValueError("Incomplete SUMO run")
    net=ET.parse(fcd.parent/"network.net.xml").getroot()
    points={j.attrib["id"]:(float(j.attrib["x"]),float(j.attrib["y"])) for j in net.findall("junction") if j.get("type")=="traffic_light"}
    if not points:raise ValueError("No traffic-light junctions")
    seen={}
    requested=set(times)
    for _,step in ET.iterparse(fcd,events=("end",)):
        if step.tag!="timestep":continue
        t=float(step.attrib["time"])
        if t in requested:
            stopped=[(float(v.attrib["x"]),float(v.attrib["y"])) for v in step.findall("vehicle") if float(v.attrib["speed"])<.1]
            truth={k:int(any(math.dist(x,v)<=radius for v in stopped)) for k,x in points.items()}
            seen[t]=dict(truth=truth,stopped_vehicles=len(stopped))
        step.clear()
    if set(seen)!=requested:raise ValueError("Requested snapshot times missing from FCD")
    return points,seen,sha(fcd)

def run(root,out,times,seeds,uavs,steps,budget,radius,sensitivity,specificity):
    if not times or len(set(times))!=len(times) or not all(math.isfinite(x) and x>=0 for x in times):raise ValueError("Distinct finite nonnegative snapshot times required")
    if not (1<=seeds<=1000 and 1<=uavs<=20 and 1<=steps<=1000 and budget>0 and radius>0 and .5<sensitivity<1 and .5<specificity<1):raise ValueError("Invalid experiment settings")
    points,snaps,checksum=snapshots(root,times,radius)
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    start=(statistics.mean(x[0] for x in points.values()),statistics.mean(x[1] for x in points.values()))
    config={"origin":"simulation","source_fcd_sha256":checksum,"truth_definition":"Traffic-light junction within radius of at least one SUMO vehicle traveling below 0.1 m/s at a fixed snapshot","radius_m":radius,"times_s":times,"uavs":uavs,"steps":steps,"seeds":seeds,"budget_m_per_uav":budget,"sensor_sensitivity_assumption":sensitivity,"sensor_specificity_assumption":specificity,"weight":.2,"start_xy_m":start,"limitations":"SUMO hypothetical demand; stopped vehicles may be routine red-light stops. Static snapshots; idealized independent sensor errors and sequential dispatch, no actual imagery/occlusion/flight dynamics. Not field evidence."}
    (out/"manifest.json").write_text(json.dumps(config,indent=2))
    (out/"inputs.json").write_text(json.dumps({"junctions_xy_m":points,"snapshots":snaps},indent=2))
    rows=[]
    with (out/"trace.jsonl").open("w") as f:
        for t in times:
            truth=snaps[t]["truth"]
            for seed in range(seeds):
                for policy in POLICIES:
                    m,trace=simulate(points,truth,start,seed,policy,uavs,steps,budget,sensitivity,specificity,.2,distance=math.dist)
                    rows.append(dict(snapshot_s=t,positive_junctions=sum(truth.values()),**m))
                    for event in trace:
                        # benchmark uses legacy lat/lon names; this scenario is Cartesian.
                        event["x_m"]=event.pop("lat");event["y_m"]=event.pop("lon")
                        f.write(json.dumps(dict(origin="simulation",snapshot_s=t,seed=seed,policy=policy,**event))+"\n")
    with (out/"metrics.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    summary={}
    for policy in POLICIES:
        group=[r for r in rows if r["policy"]==policy]
        summary[policy]={k:{"mean":statistics.mean(r[k] for r in group),"sample_sd":statistics.stdev(r[k] for r in group) if len(group)>1 else None} for k in ("coverage","entropy_bits","brier","f1","travel_m","observations")}
    result={"origin":"simulation","junctions":len(points),"snapshot_positive_counts":{str(t):sum(s["truth"].values()) for t,s in snaps.items()},"runs":len(rows),"summary":summary}
    (out/"summary.json").write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2));return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--traffic",required=True,type=Path);p.add_argument("--out",required=True,type=Path)
    p.add_argument("--times",nargs="+",type=float,default=[300,600,899]);p.add_argument("--seeds",type=int,default=20)
    p.add_argument("--uavs",type=int,default=2);p.add_argument("--steps",type=int,default=25)
    p.add_argument("--budget-m",type=float,default=700);p.add_argument("--radius-m",type=float,default=25)
    p.add_argument("--sensitivity",type=float,default=.9);p.add_argument("--specificity",type=float,default=.9)
    a=p.parse_args()
    run(a.traffic,a.out,a.times,a.seeds,a.uavs,a.steps,a.budget_m,a.radius_m,a.sensitivity,a.specificity)
if __name__=="__main__":main()
