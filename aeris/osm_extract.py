"""Fetch a small real OSM XML bounding box for SUMO; preserve the original extract."""
import argparse,json,urllib.parse,urllib.request
from datetime import datetime,timezone
from pathlib import Path
import xml.etree.ElementTree as ET
from .benchmark import sha

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("south",type=float);p.add_argument("west",type=float)
    p.add_argument("north",type=float);p.add_argument("east",type=float)
    p.add_argument("--out",required=True,type=Path)
    a=p.parse_args()
    if not (-90<=a.south<a.north<=90 and -180<=a.west<a.east<=180 and (a.north-a.south)*(a.east-a.west)<=.01):
        p.error("Use a small valid bounding box")
    url="https://api.openstreetmap.org/api/0.6/map?"+urllib.parse.urlencode({"bbox":f"{a.west},{a.south},{a.east},{a.north}"})
    if a.out.exists(): p.error("Output already exists")
    req=urllib.request.Request(url,headers={"User-Agent":"AERIS research small-region extract/0.2"})
    with urllib.request.urlopen(req,timeout=90) as response:
        payload=response.read(50_000_001)
    if len(payload)>50_000_000: raise RuntimeError("Extract too large")
    if ET.fromstring(payload).tag!="osm": raise RuntimeError("Invalid OSM XML")
    a.out.parent.mkdir(parents=True,exist_ok=True)
    with a.out.open("xb") as f: f.write(payload)
    a.out.with_suffix(a.out.suffix+".manifest.json").write_text(json.dumps({"origin":"OpenStreetMap","url":url,"retrieved_at":datetime.now(timezone.utc).isoformat(),"sha256":sha(a.out),"license":"ODbL","attribution":"© OpenStreetMap contributors"},indent=2))
    print(a.out)
if __name__=="__main__": main()
