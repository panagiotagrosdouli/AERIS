"""Discrete-event V2I packet queue abstraction using actual archived SUMO positions.

Independent RSU queues, distance-dependent hypothetical loss, explicit deadlines.
Not ns-3, 802.11p, C-V2X, real radio measurements or standards compliance.
"""
import argparse,csv,json,math,random,statistics,xml.etree.ElementTree as ET
from pathlib import Path
from .benchmark import sha
from .replay import unique,load_json

def packet_batch(vehicles,rsus,t,available,seed,range_m,bitrate,packet_bytes,deadline_s):
    result=[]
    service=packet_bytes*8/bitrate
    for vehicle,x,y in sorted(vehicles,key=lambda v:random.Random(f"{seed}:{t}:{v[0]}:order").random()):
        distance,rsu=min((math.hypot(x-a,y-b),k) for k,a,b in rsus)
        record={"time_s":t,"vehicle":vehicle,"rsu":rsu,"distance_m":distance,"latency_ms":None}
        if distance>range_m:record["status"]="out_of_range"
        else:
            start=max(t,available.get(rsu,t));finish=start+service
            if finish-t>deadline_s:record["status"]="deadline_drop"
            else:
                available[rsu]=finish
                loss=.02+.48*(distance/range_m)**2
                if random.Random(f"{seed}:{t}:{vehicle}:loss").random()<loss:record["status"]="channel_drop"
                else:record.update(status="delivered",latency_ms=(finish-t)*1000)
        result.append(record)
    return result

def analyze(root,out):
    path=unique(Path(root),"trajectories.xml")
    if load_json(path.parent/"manifest.json")["status"]!="completed":raise ValueError("Incomplete SUMO run")
    net=ET.parse(path.parent/"network.net.xml").getroot()
    rsus=sorted((j.attrib["id"],float(j.attrib["x"]),float(j.attrib["y"])) for j in net.findall("junction") if j.get("type")=="traffic_light")
    if not rsus:raise ValueError("No hypothetical RSU locations")
    frames=[]
    for _,step in ET.iterparse(path,events=("end",)):
        if step.tag=="timestep":
            frames.append((float(step.attrib["time"]),[(v.attrib["id"],float(v.attrib["x"]),float(v.attrib["y"])) for v in step.findall("vehicle")]))
            step.clear()
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    rows=[]
    with (out/"packets.jsonl").open("w") as f:
        for bitrate in (64000,256000,1000000):
            for seed in range(5):
                available={};statuses={k:0 for k in ("delivered","out_of_range","deadline_drop","channel_drop")};lat=[]
                for t,vehicles in frames:
                    for p in packet_batch(vehicles,rsus,t,available,seed,100,bitrate,512,.1):
                        statuses[p["status"]]+=1
                        if p["latency_ms"] is not None:lat.append(p["latency_ms"])
                        f.write(json.dumps(dict(seed=seed,bitrate_bps=bitrate,origin="simulation",**p))+"\n")
                total=sum(statuses.values())
                if not total:raise ValueError("No packets generated")
                rows.append(dict(bitrate_bps=bitrate,seed=seed,generated=total,**statuses,delivery_fraction=statuses["delivered"]/total,mean_delivered_latency_ms=statistics.mean(lat) if lat else None,p95_delivered_latency_ms=sorted(lat)[math.ceil(.95*len(lat))-1] if lat else None))
    with (out/"metrics.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    result={"origin":"simulation","source_fcd_sha256":sha(path),"model":"independent RSU serialized queue abstraction","range_m":100,"packet_bytes":512,"deadline_ms":100,"loss_assumption":"0.02 + 0.48*(distance/range)^2","rsu_count":len(rsus),"runs":len(rows),"summary":{str(b):{k:statistics.mean(r[k] for r in rows if r["bitrate_bps"]==b and r[k] is not None) for k in ("delivery_fraction","mean_delivered_latency_ms","p95_delivered_latency_ms","deadline_drop","channel_drop","out_of_range") if any(r["bitrate_bps"]==b and r[k] is not None for r in rows)} for b in (64000,256000,1000000)},"limitations":"One packet per vehicle per archived sample, static position during packet, independent RSUs, no shared RF interference, retransmissions, MAC/PHY or standards protocol. Parameters hypothetical; not measured radio latency."}
    (out/"metrics.json").write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--traffic",required=True,type=Path);p.add_argument("--out",required=True,type=Path)
    a=p.parse_args();analyze(a.traffic,a.out)
