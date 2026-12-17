"""Receive-only PX4 SITL smoke probe. Intended for isolated simulator namespace."""
import argparse,collections,json,time
from pathlib import Path

def capture(out,seconds):
    from pymavlink import mavutil
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    link=mavutil.mavlink_connection("udpin:127.0.0.1:14550")
    started=time.monotonic();counts=collections.Counter();sources=set();px4_sources=set()
    try:
        with (out/"telemetry.jsonl").open("w") as f:
            while time.monotonic()-started<seconds:
                msg=link.recv_match(type=["HEARTBEAT","LOCAL_POSITION_NED","ATTITUDE","GLOBAL_POSITION_INT"],blocking=True,timeout=1)
                if msg is None:continue
                kind=msg.get_type();ident=(msg.get_srcSystem(),msg.get_srcComponent())
                if kind=="HEARTBEAT" and msg.autopilot==mavutil.mavlink.MAV_AUTOPILOT_PX4:px4_sources.add(ident)
                sources.add(ident);counts[kind]+=1
                f.write(json.dumps({"origin":"sitl","elapsed_s":time.monotonic()-started,"system_id":ident[0],"component_id":ident[1],"message":msg.to_dict()})+"\n")
                if px4_sources and counts["HEARTBEAT"]>=3 and counts["ATTITUDE"]>=20 and counts["LOCAL_POSITION_NED"]>=3:break
    finally:link.close()
    success=bool(px4_sources and counts["HEARTBEAT"]>=3 and counts["ATTITUDE"]>=20 and counts["LOCAL_POSITION_NED"]>=3)
    result={"origin":"sitl","probe":"receive-only; no arm, takeoff, or mission commands","completed":success,"counts":dict(counts),"px4_sources":sorted(px4_sources),"all_sources":sorted(sources),"wall_duration_s":time.monotonic()-started,"limitations":"Startup and telemetry integration only. No autonomous flight, field operation or OSM scene asserted."}
    (out/"metrics.json").write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
    if not success:raise RuntimeError("Insufficient simulator telemetry")
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",required=True,type=Path);p.add_argument("--seconds",type=float,default=120)
    a=p.parse_args()
    if not 5<=a.seconds<=300:p.error("Probe duration must be 5–300 seconds")
    capture(a.out,a.seconds)
if __name__=="__main__":main()
