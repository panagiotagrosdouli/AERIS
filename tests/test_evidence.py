import csv,json
import pytest
from aeris.evidence import effects,scenario_evidence,POLICIES,METRICS

def test_leave_one_out():
    r=effects([-2.,0.,1.])
    assert r["mean"]==pytest.approx(-1/3)
    assert r["leave_one_out_min"]==-1 and r["leave_one_out_max"]==.5
    assert (r["negative"],r["positive"],r["ties"])==(1,1,1)

def test_scenario_audit(tmp_path):
    scenarios=[{"sumo_seed":i,"departure_period_s":4} for i in range(6)]
    (tmp_path/"manifest.json").write_text(json.dumps({"origin":"simulation","status":"completed","scenarios":scenarios,"sensor_seeds":[10],"osm_sha256":"fixture"}))
    rows=[dict(scenario=i,seed=10,policy=p,sumo_seed=i,period_s=4,mean_brier=.1,coverage=.2,travel_m=3) for i in range(6) for p in POLICIES]
    with (tmp_path/"metrics.csv").open("w") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    s={"origin":"simulation","scenario_count":6,"runs":30,"summary":{p:{a:{"mean":v} for a,v in zip(METRICS,[.1,.2,3])} for p in POLICIES}}
    (tmp_path/"summary.json").write_text(json.dumps(s))
    assert scenario_evidence(tmp_path)["paired_coverage_active_minus"]["active"]["mean_brier"]["ties"]==6
    s["runs"]=29;(tmp_path/"summary.json").write_text(json.dumps(s))
    with pytest.raises(ValueError):scenario_evidence(tmp_path)
