"""Capture actual incoming position and heartbeat telemetry, without flight commands."""
import argparse,json,time
from pathlib import Path
from datetime import datetime,timezone

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--connection",required=True)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--seconds",type=float,default=60)
    p.add_argument("--baud",type=int,default=57600)
    p.add_argument("--origin",choices=["field","sitl","unknown"],default="unknown")
    a=p.parse_args()
    if not 0<a.seconds<=86400: p.error("duration must be 0..86400 seconds")
    from pymavlink import mavutil
    link=mavutil.mavlink_connection(a.connection,baud=a.baud)
    count=0
    try:
        until=time.monotonic()+a.seconds
        with a.output.open("x",encoding="utf-8") as out:
            while time.monotonic()<until:
                msg=link.recv_match(type=["GLOBAL_POSITION_INT","HEARTBEAT"],blocking=True,timeout=min(1,max(0,until-time.monotonic())))
                if msg is None: continue
                out.write(json.dumps({"received_at":datetime.now(timezone.utc).isoformat(),"origin":a.origin,"system_id":msg.get_srcSystem(),"component_id":msg.get_srcComponent(),"message":msg.to_dict()})+"\n")
                out.flush()
                count+=1
    finally:
        link.close()
    print(f"Captured {count} received messages")
    if not count: raise SystemExit(2)
if __name__=="__main__": main()
