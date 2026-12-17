"""Headless PyBullet translational UAV dynamics over real OSM geometry.

An ideal thrust-vector vehicle, NOT a motor/attitude/autopilot or flight-safety model.
"""
import argparse,csv,json,math,xml.etree.ElementTree as ET
from pathlib import Path
from .benchmark import sha

DRIVABLE={"motorway","trunk","primary","secondary","tertiary","residential","unclassified","service","living_street","motorway_link","trunk_link","primary_link","secondary_link","tertiary_link"}

def norm(v): return math.sqrt(sum(x*x for x in v))
def clamp_norm(v,limit):
    n=norm(v)
    return [x*min(1,limit/n) for x in v] if n else list(v)

def route(osm,cap_m=180):
    root=ET.parse(osm).getroot()
    nodes={n.attrib["id"]:(float(n.attrib["lat"]),float(n.attrib["lon"])) for n in root.findall("node")}
    choices=[]
    for w in root.findall("way"):
        tags={t.attrib["k"]:t.attrib["v"] for t in w.findall("tag")}
        if tags.get("highway") not in DRIVABLE: continue
        refs=[n.attrib["ref"] for n in w.findall("nd")]
        if len(refs)<2 or any(n not in nodes for n in refs): continue
        origin=nodes[refs[0]]
        xy=[(6371008.8*math.radians(nodes[n][1]-origin[1])*math.cos(math.radians(origin[0])),6371008.8*math.radians(nodes[n][0]-origin[0])) for n in refs]
        points=[xy[0]]; length=0.
        for point in xy[1:]:
            prev=points[-1]
            d=math.dist(prev,point)
            if d<.01: continue
            if length+d>cap_m:
                r=(cap_m-length)/d
                if r>0: points.append(tuple(a+r*(b-a) for a,b in zip(prev,point)))
                length=cap_m
                break
            points.append(point);length+=d
        if length>=25: choices.append((length,w.attrib["id"],origin,points))
    if not choices: raise ValueError("No complete drivable OSM way of at least 25 m")
    length,way,origin,points=max(choices,key=lambda a:(a[0],a[1]))
    return dict(way_id=way,origin_latlon=origin,points_xy=points,route_length_m=length)

def simulate(osm,out,altitude=20.,speed=6.):
    import pybullet as p
    if not 5<=altitude<=100 or not 1<=speed<=12: raise ValueError("Invalid scenario")
    osm,out=Path(osm),Path(out)
    path=route(osm)
    targets=[(x,y,altitude) for x,y in path["points_xy"]]
    out.mkdir(parents=True,exist_ok=False)
    dt=1/120
    mass=1.5
    gravity=9.81
    max_thrust=2*mass*gravity
    manifest={"origin":"simulation","engine":"PyBullet","engine_api_version":p.getAPIVersion(),"osm_sha256":sha(osm),"osm_attribution":"© OpenStreetMap contributors, ODbL","route":path,"altitude_m":altitude,"speed_command_m_s":speed,"mass_kg":mass,"timestep_s":dt,"max_thrust_n":max_thrust,"status":"running","limitations":"Ideal thrust vector, flat ground, no motor or attitude dynamics, no obstacle/airspace/wind/battery model, not an actual or safe flight route."}
    def save(): (out/"manifest.json").write_text(json.dumps(manifest,indent=2))
    save()
    client=p.connect(p.DIRECT)
    if client<0: raise RuntimeError("Cannot connect to physics engine")
    try:
        p.setGravity(0,0,-gravity,physicsClientId=client)
        p.setTimeStep(dt,physicsClientId=client)
        shape=p.createCollisionShape(p.GEOM_SPHERE,radius=.25,physicsClientId=client)
        body=p.createMultiBody(baseMass=mass,baseCollisionShapeIndex=shape,basePosition=targets[0],physicsClientId=client)
        p.changeDynamics(body,-1,linearDamping=0,angularDamping=0,physicsClientId=client)
        ground=p.createCollisionShape(p.GEOM_PLANE,physicsClientId=client)
        p.createMultiBody(baseMass=0,baseCollisionShapeIndex=ground,physicsClientId=client)
        target=1; total_distance=0.; max_v=0.; min_z=altitude; max_z=altitude
        prev=targets[0]
        max_steps=int((path["route_length_m"]/speed*4+len(targets)*15+60)/dt)
        with (out/"trajectory.csv").open("w",newline="") as f:
            writer=csv.writer(f);writer.writerow(["sim_time_s","east_m","north_m","up_m","vx","vy","vz","thrust_n","target_index"])
            for i in range(max_steps):
                pos,_=p.getBasePositionAndOrientation(body,physicsClientId=client)
                vel,_=p.getBaseVelocity(body,physicsClientId=client)
                total_distance+=math.dist(prev,pos);prev=pos
                max_v=max(max_v,norm(vel));min_z=min(min_z,pos[2]);max_z=max(max_z,pos[2])
                err=[a-b for a,b in zip(targets[target],pos)]
                if norm(err)<.65 and norm(vel)<.75:
                    target+=1
                    if target==len(targets):
                        writer.writerow([i*dt,*pos,*vel,0,target]);break
                    err=[a-b for a,b in zip(targets[target],pos)]
                desired=clamp_norm([1.2*x for x in err],speed)
                accel=[2.5*(v-x) for v,x in zip(desired,vel)]
                force=clamp_norm([mass*accel[0],mass*accel[1],mass*(accel[2]+gravity)],max_thrust)
                if i%12==0: writer.writerow([i*dt,*pos,*vel,norm(force),target])
                p.applyExternalForce(body,-1,force,pos,p.WORLD_FRAME,physicsClientId=client)
                p.stepSimulation(physicsClientId=client)
        metrics={"origin":"simulation","waypoints_total":len(targets),"waypoints_reached":target,"completed":target==len(targets),"duration_s":i*dt,"path_length_m":total_distance,"max_speed_m_s":max_v,"min_altitude_m":min_z,"max_altitude_m":max_z}
        (out/"metrics.json").write_text(json.dumps(metrics,indent=2))
        if not metrics["completed"]: raise RuntimeError("Waypoint sequence not completed within model time budget")
        manifest["status"]="completed"
        return metrics
    except Exception:
        manifest["status"]="failed";raise
    finally:
        p.disconnect(client);save()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--osm",required=True,type=Path)
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--altitude",type=float,default=20)
    parser.add_argument("--speed",type=float,default=6)
    a=parser.parse_args()
    print(json.dumps(simulate(a.osm,a.out,a.altitude,a.speed),indent=2))
if __name__=="__main__": main()
