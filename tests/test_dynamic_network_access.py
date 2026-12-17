import math
from fastapi.testclient import TestClient
from aeris.api import app
from aeris.dynamic_perception import simulate,view_quality
from aeris.packet_network import packet_batch

def test_dynamic_budget_and_noise():
    pts={"a":(0,0),"b":(80,0),"c":(160,0)}
    states={0:{"truth":{"a":1,"b":0,"c":0}},20:{"truth":{"a":0,"b":1,"c":0}}}
    for policy in ("active","nearest","fixed"):
        m,tr=simulate(pts,states,1,policy,budget=50,max_move=30)
        assert (m,tr)==simulate(pts,states,1,policy,budget=50,max_move=30)
        assert 0<=m["mean_brier"]<=1 and 0<=m["coverage"]<=1
        for u in (0,1):
            assert sum(r["travel_m"] for r in tr if r["uav"]==u)<=50+1e-8
        assert all(r["travel_m"]<=30+1e-8 for r in tr)
    assert view_quality(0,100)>view_quality(90,100)

def test_packet_accounting():
    rsus=[("r",0,0)]
    rows=packet_batch([("a",0,0),("b",0,0),("c",200,0)],rsus,0,{},1,100,64000,512,.1)
    assert sum(r["status"]=="out_of_range" for r in rows)==1
    assert sum(r["status"]=="deadline_drop" for r in rows)==1
    assert len(rows)==3

def test_token_gate(tmp_path,monkeypatch):
    monkeypatch.setenv("AERIS_DB",str(tmp_path/"test.db"))
    monkeypatch.setenv("AERIS_API_TOKEN","test-secret")
    c=TestClient(app)
    assert c.get("/health").status_code==200
    assert c.get("/roads").status_code==401
    assert c.get("/roads",headers={"Authorization":"Bearer wrong"}).status_code==401
    r=c.get("/roads",headers={"Authorization":"Bearer test-secret"})
    assert r.status_code==200 and r.headers["cache-control"]=="no-store"
