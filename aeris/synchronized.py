"""Exact-epoch synchronized replay of archived dynamic inspection decisions."""
import json,math
from pathlib import Path
from .benchmark import sha

def synchronized(traffic,root):
    root=Path(root)
    folder=root/"dynamic" if (root/"dynamic").is_dir() else root
    manifest=json.loads((folder/"manifest.json").read_text())
    summary=json.loads((folder/"summary.json").read_text())
    trace=folder/"trace.jsonl"
    if manifest["origin"]!="simulation" or summary["origin"]!="simulation" or manifest["source_fcd_sha256"]!=traffic["sha256"]:raise ValueError("Dynamic trace does not match SUMO source")
    times=manifest["times_s"]
    if sorted(set(times))!=times or not times or not set(times)<=set(r[0] for r in traffic["frames"]):raise ValueError("Dynamic epochs not present in traffic replay")
    epochs={str(int(t) if int(t)==t else t):{} for t in times}
    policies=("active","nearest","fixed")
    for line in trace.read_text().splitlines():
        r=json.loads(line)
        if r["seed"]!=0:continue
        if r["origin"]!="simulation" or r["policy"] not in policies:raise ValueError("Invalid dynamic trace origin")
        t=r["time_s"];key=str(int(t) if int(t)==t else t)
        if key not in epochs:raise ValueError("Unexpected epoch")
        xy=r["xy_m"]
        if len(xy)!=2 or not all(math.isfinite(x) for x in xy):raise ValueError("Invalid coordinates")
        epochs[key].setdefault(r["policy"],[]).append({"uav":r["uav"],"xy":xy,"observed":r["observed_ids"]})
    for e in epochs.values():
        for policy in policies:
            if sorted(r["uav"] for r in e.get(policy,[]))!=list(range(manifest["uavs"])):raise ValueError("Incomplete dynamic replay")
    return {"origin":"simulation","source_fcd_sha256":traffic["sha256"],"trace_sha256":sha(trace),"epochs":epochs,"times_s":times,"policies":policies,"seed":0,"summary":summary,"limitations":"Positions and observed junctions at exact SUMO epochs only. No interpolation, altitude, physics coupling, or control of SUMO traffic."}
