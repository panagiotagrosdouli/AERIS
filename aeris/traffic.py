"""Execute Eclipse SUMO on a real OSM XML extract and an explicit demand file."""
import argparse
import json
import shutil
import statistics
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from .benchmark import sha

def run(osm,routes,out,seed,end,demand_origin):
    osm,routes,out=map(lambda p:Path(p).resolve(),(osm,routes,out))
    if not osm.is_file() or not routes.is_file(): raise ValueError("OSM XML and SUMO route files are required")
    if end<=0: raise ValueError("End time must be positive")
    netconvert=shutil.which("netconvert")
    sumo=shutil.which("sumo")
    if not netconvert or not sumo: raise RuntimeError("Install Eclipse SUMO including netconvert")
    out.mkdir(parents=True,exist_ok=False)
    net=out/"network.net.xml"
    commands=[[netconvert,"--osm-files",str(osm),"--output-file",str(net)],[sumo,"--net-file",str(net),"--route-files",str(routes),"--seed",str(seed),"--end",str(end),"--tripinfo-output",str(out/"trips.xml"),"--summary-output",str(out/"summary.xml"),"--fcd-output",str(out/"trajectories.xml"),"--no-step-log","true"]]
    manifest={"origin":"simulation","demand_origin":demand_origin,"osm_sha256":sha(osm),"routes_sha256":sha(routes),"seed":seed,"end_s":end,"commands":commands,"sumo_version":subprocess.check_output([sumo,"--version"],text=True).splitlines()[0],"status":"running"}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2))
    try:
        for i,cmd in enumerate(commands):
            with (out/f"engine-{i}.log").open("w") as log:
                subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True)
        trips=ET.parse(out/"trips.xml").getroot().findall("tripinfo")
        steps=ET.parse(out/"summary.xml").getroot().findall("step")
        durations=[float(x.attrib["duration"]) for x in trips]
        waiting=[float(x.attrib["waitingTime"]) for x in trips]
        result={"origin":"simulation","completed_trips":len(trips),"mean_completed_trip_duration_s":statistics.mean(durations) if durations else None,"mean_completed_trip_waiting_s":statistics.mean(waiting) if waiting else None,"last_summary_step":steps[-1].attrib if steps else None}
        (out/"metrics.json").write_text(json.dumps(result,indent=2))
        manifest["status"]="completed"
        return result
    except Exception:
        manifest["status"]="failed"
        raise
    finally:
        (out/"manifest.json").write_text(json.dumps(manifest,indent=2))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--osm",required=True,type=Path)
    p.add_argument("--routes",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--seed",type=int,default=42)
    p.add_argument("--end",type=float,default=3600)
    p.add_argument("--demand-origin",required=True,help="Document observed/calibrated/scenario demand provenance")
    a=p.parse_args()
    print(json.dumps(run(a.osm,a.routes,a.out,a.seed,a.end,a.demand_origin),indent=2))
if __name__=="__main__": main()
