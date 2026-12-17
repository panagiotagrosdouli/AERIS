"""Import real OSM road segments from a bounding box (south west north east)."""
import argparse,json,urllib.parse,urllib.request
from .store import db

def parse(payload):
    rows=[]
    for way in payload["elements"]:
        if way.get("type")!="way": continue
        coords=way.get("geometry",[])
        nodes=way.get("nodes",[])
        if len(coords)!=len(nodes): continue
        for i,(a,b) in enumerate(zip(coords,coords[1:])):
            if not a or not b: continue
            rows.append((f'{way["id"]}:{nodes[i]}:{nodes[i+1]}',way.get("tags",{}).get("name","Unnamed road"),a["lat"],a["lon"],b["lat"],b["lon"]))
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("south","west","north","east"): p.add_argument(key,type=float)
    a=p.parse_args()
    if not (-90<=a.south<a.north<=90 and -180<=a.west<a.east<=180 and (a.north-a.south)*(a.east-a.west)<=0.01):
        p.error("invalid or overly large bounding box")
    query=f'[out:json][timeout:60];way["highway"~"^(motorway|trunk|primary|secondary|tertiary|residential|unclassified|service|living_street|motorway_link|trunk_link|primary_link|secondary_link|tertiary_link)$"]({a.south},{a.west},{a.north},{a.east});out geom;'
    req=urllib.request.Request("https://overpass-api.de/api/interpreter",data=urllib.parse.urlencode({"data":query}).encode(),headers={"User-Agent":"AERIS research road importer/0.1"})
    with urllib.request.urlopen(req,timeout=90) as r: payload=json.load(r)
    if payload.get("remark"): raise RuntimeError(payload["remark"])
    rows=parse(payload)
    with db() as c:
        c.executemany("INSERT INTO roads VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,lat1=excluded.lat1,lon1=excluded.lon1,lat2=excluded.lat2,lon2=excluded.lon2",rows)
    print(f"Imported {len(rows)} OSM road segments")
if __name__=="__main__": main()
