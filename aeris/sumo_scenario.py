"""Generate explicitly hypothetical demand for a real OSM network and execute SUMO."""
import argparse,json,os,shutil,subprocess,sys
from pathlib import Path
from .traffic import run

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--osm",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--sumo-home",type=Path,default=os.environ.get("SUMO_HOME"))
    p.add_argument("--period",type=float,required=True,help="Scenario mean departure interval, not measured demand")
    p.add_argument("--end",type=float,default=3600)
    p.add_argument("--seed",type=int,default=42)
    a=p.parse_args()
    if not a.osm.is_file() or a.period<=0 or a.end<=0: p.error("Invalid input")
    if not a.sumo_home: p.error("Set SUMO_HOME or pass --sumo-home")
    tool=Path(a.sumo_home)/"tools"/"randomTrips.py"
    if not tool.is_file() or not shutil.which("netconvert"): p.error("Install SUMO tools and binaries")
    out=a.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    network=out/"network.net.xml"
    subprocess.run(["netconvert","--osm-files",str(a.osm.resolve()),"--output-file",str(network)],check=True)
    routes=out/"scenario.rou.xml"
    subprocess.run([sys.executable,str(tool),"-n",str(network),"-r",str(routes),"-o",str(out/"scenario.trips.xml"),"-b","0","-e",str(a.end),"-p",str(a.period),"--seed",str(a.seed),"--vehicle-class","passenger","--validate"],check=True)
    result=run(a.osm,routes,out/"run",a.seed,a.end,f"Hypothetical SUMO randomTrips demand, departure period={a.period}s; not measured traffic")
    print(json.dumps(result,indent=2))
if __name__=="__main__": main()
