from fastapi.testclient import TestClient
from aeris.api import app
from aeris.store import db

def test_task_and_geojson(tmp_path,monkeypatch):
    monkeypatch.setenv("AERIS_DB",str(tmp_path/"ops.db"))
    c=TestClient(app)
    with db() as con:
        con.execute("INSERT INTO roads VALUES(?,?,?,?,?,?)",("r1","Fixture road",40,23,41,23))
    g=c.get("/roads.geojson").json()
    assert g["features"][0]["geometry"]["coordinates"]==[[23,40],[23,41]]
    r=c.post("/maintenance",json={"road_id":"r1","description":"Test fixture","reviewer":"test","priority":"medium"})
    assert r.status_code==201
    url="/maintenance/"+r.json()["id"]
    assert c.patch(url,json={"status":"resolved","reviewer":"test","note":"not allowed"}).status_code==409
    assert c.patch(url,json={"status":"in_progress","reviewer":"test","note":"started"}).status_code==200
    assert c.patch(url,json={"status":"resolved","reviewer":"test","note":"completed"}).status_code==200
    assert len(c.get(url+"/events").json())==3
