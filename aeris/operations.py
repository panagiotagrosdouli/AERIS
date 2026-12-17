"""Human-confirmed maintenance task register, separate from model estimates."""
import uuid
from datetime import datetime,timezone
from typing import Literal
from fastapi import APIRouter,HTTPException
from pydantic import BaseModel,Field
from .store import db

router=APIRouter(tags=["maintenance"])
Status=Literal["open","in_progress","resolved","cancelled"]
class Task(BaseModel):
    road_id:str=Field(min_length=1,max_length=128)
    description:str=Field(min_length=1,max_length=2000)
    reviewer:str=Field(min_length=1,max_length=128)
    priority:Literal["low","medium","high"]

class Transition(BaseModel):
    status:Status
    reviewer:str=Field(min_length=1,max_length=128)
    note:str=Field(min_length=1,max_length=2000)

def schema(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS maintenance(id TEXT PRIMARY KEY,road_id TEXT NOT NULL REFERENCES roads(id),description TEXT NOT NULL,priority TEXT NOT NULL,status TEXT NOT NULL,created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS maintenance_events(id INTEGER PRIMARY KEY,task_id TEXT NOT NULL REFERENCES maintenance(id),status TEXT NOT NULL,reviewer TEXT NOT NULL,note TEXT NOT NULL,created_at TEXT NOT NULL);
    """)

def now(): return datetime.now(timezone.utc).isoformat()

@router.post("/maintenance",status_code=201)
def create(task:Task):
    ident=str(uuid.uuid4())
    stamp=now()
    with db() as c:
        schema(c)
        c.execute("BEGIN IMMEDIATE")
        if not c.execute("SELECT 1 FROM roads WHERE id=?",(task.road_id,)).fetchone(): raise HTTPException(404,"Unknown road")
        c.execute("INSERT INTO maintenance VALUES(?,?,?,?,?,?)",(ident,task.road_id,task.description,task.priority,"open",stamp))
        c.execute("INSERT INTO maintenance_events(task_id,status,reviewer,note,created_at) VALUES(?,?,?,?,?)",(ident,"open",task.reviewer,task.description,stamp))
    return {"id":ident,"status":"open"}

@router.get("/maintenance")
def tasks():
    with db() as c:
        schema(c)
        return [dict(r) for r in c.execute("SELECT * FROM maintenance ORDER BY created_at DESC")]

@router.get("/maintenance/{ident}/events")
def events(ident:str):
    with db() as c:
        schema(c)
        if not c.execute("SELECT 1 FROM maintenance WHERE id=?",(ident,)).fetchone(): raise HTTPException(404,"Unknown task")
        return [dict(r) for r in c.execute("SELECT * FROM maintenance_events WHERE task_id=? ORDER BY id",(ident,))]

@router.patch("/maintenance/{ident}")
def transition(ident:str,t:Transition):
    allowed={"open":{"in_progress","cancelled"},"in_progress":{"resolved","cancelled"},"resolved":set(),"cancelled":set()}
    with db() as c:
        schema(c)
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT status FROM maintenance WHERE id=?",(ident,)).fetchone()
        if not row: raise HTTPException(404,"Unknown task")
        if t.status not in allowed[row["status"]]: raise HTTPException(409,"Invalid status transition")
        c.execute("UPDATE maintenance SET status=? WHERE id=?",(t.status,ident))
        c.execute("INSERT INTO maintenance_events(task_id,status,reviewer,note,created_at) VALUES(?,?,?,?,?)",(ident,t.status,t.reviewer,t.note,now()))
    return {"id":ident,"status":t.status}
