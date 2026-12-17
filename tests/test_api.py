from fastapi.testclient import TestClient
from aeris.api import app
from aeris.store import db
from aeris.osm import parse

def test_pipeline(tmp_path,monkeypatch):
    monkeypatch.setenv("AERIS_DB",str(tmp_path/"test.db"))
    c=TestClient(app)
    assert c.get("/roads").json()==[]
    assert c.get("/").status_code==200
    with db() as con:
        con.execute("INSERT INTO roads VALUES(?,?,?,?,?,?)",("test","Test road",40,23,40.001,23))
    obs=dict(id="event1",road_id="test",source="test fixture",observed_at="2020-01-01T00:00:00Z",positive=True,sensitivity=.9,specificity=.9)
    assert c.post("/observations",json=obs).status_code==201
    assert c.post("/observations",json=obs).status_code==409
    assert abs(c.get("/roads").json()[0]["posterior"]-.9)<1e-9
    assert c.post("/plan",json=dict(lat=40,lon=23,max_distance_m=1000,sensitivity=.9,specificity=.9)).json()["targets"][0]["road_id"]=="test"
    assert c.post("/observations",json={**obs,"id":"event2","observed_at":"2019-01-01T00:00:00Z"}).status_code==409

def test_osm_parser():
    data={"elements":[{"type":"way","id":12,"nodes":[1,2],"geometry":[{"lat":40,"lon":23},{"lat":41,"lon":23}]}]}
    assert parse(data)==[("12:1:2","Unnamed road",40,23,41,23)]
