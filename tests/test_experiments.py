from pathlib import Path
import sqlite3
import pytest
from aeris.benchmark import load_inputs,simulate
from aeris.rdd import voc

def test_paired_simulation(tmp_path):
    roads={"a":(40,23),"b":(40.001,23),"c":(40.002,23)}
    truth={"a":0,"b":1,"c":0}
    args=(roads,truth,(40,23),3,"active",2,4,300,.9,.9,.2)
    result,trace=simulate(*args)
    assert (result,trace)==simulate(*args)
    assert 0<=result["coverage"]<=1 and 0<=result["brier"]<=1
    for u in (0,1): assert sum(e["travel_m"] for e in trace if e["uav"]==u)<=300+1e-7
    assert result["observations"]==len(trace)
    assert all(0<=e["posterior"]<=1 for e in trace)

def test_labels_are_required(tmp_path):
    db=tmp_path/"fixture.db"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE roads(id TEXT,lat1 REAL,lon1 REAL,lat2 REAL,lon2 REAL)")
        c.executemany("INSERT INTO roads VALUES(?,?,?,?,?)",[("a",40,23,40,23),("b",41,23,41,23)])
    labels=tmp_path/"labels.csv"
    labels.write_text("road_id,hazard,source\na,0,fixture\nb,1,fixture\n")
    roads,truth,sources=load_inputs(db,labels)
    assert set(roads)==set(truth)=={"a","b"} and sources==["fixture"]
    labels.write_text("road_id,hazard,source\na,0,fixture\nb,1,\n")
    with pytest.raises(ValueError): load_inputs(db,labels)

def test_voc(tmp_path):
    p=tmp_path/"fixture.xml"
    p.write_text("<annotation><size><width>100</width><height>200</height></size><object><name>D40</name><bndbox><xmin>10</xmin><ymin>20</ymin><xmax>30</xmax><ymax>60</ymax></bndbox></object></annotation>")
    assert voc(p)==["3 0.20000000 0.20000000 0.20000000 0.20000000"]
