"""Fixed, bounded indoor-world mission for isolated PX4/Gazebo SITL only.

No external network, real hardware interfaces, or user-supplied flight targets.
"""
import asyncio,csv,json,math,os,time
from pathlib import Path

def assert_isolation():
    if os.environ.get("AERIS_SITL_ONLY")!="1" or set(os.listdir("/sys/class/net"))!={"lo"}:
        raise RuntimeError("Mission is restricted to an isolated loopback-only simulation container")

async def wait_sample(stream,predicate,timeout):
    async def consume():
        try:
            async for sample in stream:
                if predicate(sample):return sample
        finally:
            await stream.aclose()
        raise RuntimeError("Telemetry stream closed")
    return await asyncio.wait_for(consume(),timeout)

def position(sample):
    return [sample.position.north_m,sample.position.east_m,sample.position.down_m]

async def mission(out):
    assert_isolation()
    from mavsdk import System
    from mavsdk.offboard import PositionNedYaw
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    drone=System()
    started=time.monotonic()
    stage="connect";armed=False;offboard=False;logged=[];reached=[];task=None
    manifest={"origin":"sitl","environment":"isolated PX4/Gazebo default x500 world","status":"running","limits":"Fixed 5 m square, 5 m relative altitude; no external interfaces or real-world targets. Not a field flight or actual road mission."}
    def save(): (out/"manifest.json").write_text(json.dumps(manifest,indent=2))
    save()
    async def log():
        async for sample in drone.telemetry.position_velocity_ned():
            p=position(sample)
            if all(math.isfinite(x) for x in p):logged.append([time.monotonic()-started,stage,*p])
    try:
        await drone.connect(system_address="udpin://127.0.0.1:14540")
        await wait_sample(drone.core.connection_state(),lambda x:x.is_connected,90)
        stage="health"
        await wait_sample(drone.telemetry.health(),lambda x:x.is_global_position_ok and x.is_home_position_ok and x.is_local_position_ok,90)
        initial=position(await wait_sample(drone.telemetry.position_velocity_ned(),lambda x:all(math.isfinite(v) for v in position(x)),10))
        n,e,d=initial;alt=5.
        targets=[(n+5,e,d-alt),(n+5,e+5,d-alt),(n,e+5,d-alt),(n,e,d-alt)]
        manifest["initial_ned_m"]=initial;manifest["targets_ned_m"]=targets;save()
        task=asyncio.create_task(log())
        stage="takeoff"
        await drone.action.set_takeoff_altitude(alt)
        await drone.action.arm();armed=True
        await drone.action.takeoff()
        await wait_sample(drone.telemetry.position_velocity_ned(),lambda x:abs(position(x)[2]-(d-alt))<.8,45)
        await drone.offboard.set_position_ned(PositionNedYaw(n,e,d-alt,0))
        await asyncio.sleep(1)
        await drone.offboard.start();offboard=True
        for i,target in enumerate(targets):
            stage=f"waypoint_{i+1}"
            await drone.offboard.set_position_ned(PositionNedYaw(*target,0))
            sample=await wait_sample(drone.telemetry.position_velocity_ned(),lambda x:math.dist(position(x),target)<.6,35)
            reached.append({"index":i+1,"target":target,"actual":position(sample),"error_m":math.dist(position(sample),target),"elapsed_s":time.monotonic()-started})
        stage="land"
        await drone.offboard.stop();offboard=False
        await drone.action.land()
        await wait_sample(drone.telemetry.in_air(),lambda x:not x,45)
        await wait_sample(drone.telemetry.armed(),lambda x:not x,20)
        armed=False
        manifest["status"]="completed"
    except Exception as exc:
        manifest["status"]="failed";manifest["failure_type"]=type(exc).__name__
        if offboard:
            try:await asyncio.wait_for(drone.offboard.stop(),5)
            except Exception:pass
        if armed:
            try:await asyncio.wait_for(drone.action.land(),5)
            except Exception:pass
        raise
    finally:
        if task:
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)
        with (out/"trajectory.csv").open("w",newline="") as f:
            w=csv.writer(f);w.writerow(["wall_time_s","stage","north_m","east_m","down_m"]);w.writerows(logged)
        metrics={"origin":"sitl","completed":manifest["status"]=="completed","waypoints_reached":len(reached),"waypoints_total":4,"samples":len(logged),"waypoint_errors":reached,"wall_duration_s":time.monotonic()-started,"landing_and_disarm_confirmed":manifest["status"]=="completed"}
        (out/"metrics.json").write_text(json.dumps(metrics,indent=2,allow_nan=False));save();print(json.dumps(metrics,indent=2))
    if not logged:raise RuntimeError("No recorded trajectory")
    return metrics

if __name__=="__main__":
    # Fixed output directory and endpoint: the CI harness provides only loopback SITL.
    asyncio.run(asyncio.wait_for(mission("/out/mission"),300))
