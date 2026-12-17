from datetime import datetime,timezone
from pathlib import Path
import sqlite3
from fastapi import FastAPI,HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel,Field
from .store import db
from .core import update,entropy,information_gain,distance_m

from .access import TokenGate
app=FastAPI(title="AERIS",version="0.1.0")
app.add_middleware(TokenGate)
class Observation(BaseModel):
    id:str=Field(min_length=1,max_length=128)
    road_id:str=Field(min_length=1,max_length=128)
    source:str=Field(min_length=1,max_length=128)
    observed_at:datetime
    positive:bool
    sensitivity:float=Field(gt=0.5,lt=1)
    specificity:float=Field(gt=0.5,lt=1)

class Plan(BaseModel):
    lat:float=Field(ge=-90,le=90)
    lon:float=Field(ge=-180,le=180)
    max_distance_m:float=Field(gt=0,le=100000)
    sensitivity:float=Field(gt=0.5,lt=1)
    specificity:float=Field(gt=0.5,lt=1)
    distance_weight:float=Field(default=0.2,ge=0,le=10)
    limit:int=Field(default=10,ge=1,le=100)

@app.get("/",include_in_schema=False)
def dashboard():
    return FileResponse(Path(__file__).parent/"dashboard.html")

@app.get("/health")
def health():
    with db() as c: c.execute("SELECT 1")
    return {"status":"ok"}

@app.post("/observations",status_code=201)
def ingest(o:Observation):
    if o.observed_at.tzinfo is None: raise HTTPException(422,"Timestamp must include timezone")
    ts=o.observed_at.astimezone(timezone.utc)
    if ts>datetime.now(timezone.utc): raise HTTPException(422,"Future observations not accepted")
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM roads WHERE id=?",(o.road_id,)).fetchone(): raise HTTPException(404,"Unknown road")
        latest=c.execute("SELECT MAX(observed_at) FROM observations WHERE road_id=?",(o.road_id,)).fetchone()[0]
        stamp=ts.isoformat(timespec="microseconds")
        if latest and stamp<latest: raise HTTPException(409,"Out of order observation")
        try:
            c.execute("INSERT INTO observations VALUES(?,?,?,?,?,?,?)",(o.id,o.road_id,o.source,stamp,int(o.positive),o.sensitivity,o.specificity))
        except sqlite3.IntegrityError: raise HTTPException(409,"Duplicate observation")
    return {"id":o.id,"status":"stored"}

def road_states():
    with db() as c:
        roads=[dict(r) for r in c.execute("SELECT * FROM roads ORDER BY id")]
        states={r["id"]:r for r in roads}
        for r in roads: r.update(posterior=0.5,observation_count=0,last_observed_at=None)
        for o in c.execute("SELECT * FROM observations ORDER BY observed_at,id"):
            r=states[o["road_id"]]
            r["posterior"]=update(r["posterior"],o["positive"],o["sensitivity"],o["specificity"])
            r["observation_count"]+=1
            r["last_observed_at"]=o["observed_at"]
        for r in roads: r["entropy_bits"]=entropy(r["posterior"])
    return roads

@app.get("/roads")
def roads(): return road_states()

@app.get("/observations")
def observations(limit:int=100):
    if not 1<=limit<=1000: raise HTTPException(422,"limit must be 1..1000")
    with db() as c:
        return [dict(o) for o in c.execute("SELECT * FROM observations ORDER BY observed_at DESC,id LIMIT ?",(limit,))]

@app.post("/plan")
def plan(p:Plan):
    ranked=[]
    for r in road_states():
        lat=(r["lat1"]+r["lat2"])/2
        lon=(r["lon1"]+r["lon2"])/2
        d=distance_m((p.lat,p.lon),(lat,lon))
        if d>p.max_distance_m: continue
        gain=information_gain(r["posterior"],p.sensitivity,p.specificity)
        score=gain-p.distance_weight*d/p.max_distance_m
        if score<=0: continue
        ranked.append({"road_id":r["id"],"lat":lat,"lon":lon,"distance_m":d,"information_gain_bits":gain,"score":score})
    return {"targets":sorted(ranked,key=lambda r:(-r["score"],r["road_id"]))[:p.limit],"warning":"Inspection targets only; not safe flight routes."}

from .operations import router as operations_router
app.include_router(operations_router)

@app.get("/roads.geojson")
def geojson():
    return {"type":"FeatureCollection","features":[{"type":"Feature","id":r["id"],"geometry":{"type":"LineString","coordinates":[[r["lon1"],r["lat1"]],[r["lon2"],r["lat2"]]]},"properties":{k:v for k,v in r.items() if k not in ("lat1","lon1","lat2","lon2")}} for r in road_states()]}

@app.get("/research",include_in_schema=False)
def research_dashboard():
    import os
    report=Path(os.environ.get("AERIS_REPORT","runs/dashboard.html"))
    if not report.is_file(): raise HTTPException(404,"No archived dashboard installed. Download or build an experiment report first.")
    return FileResponse(report,media_type="text/html")
