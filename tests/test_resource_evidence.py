import csv,json,pytest
from aeris.evidence import resource_evidence

@pytest.mark.parametrize("adaptive",[False,True])
def test_resource_grid(tmp_path,adaptive):
    policies=["cooperative_voi","independent_voi","cooperative_entropy","prior_only"]
    if adaptive:policies.insert(0,"adaptive_voi")
    seeds=range(7000,7003) if adaptive else range(6000,6003)
    values=dict(loss=1.,oracle_regret=.5,brier=.1,coverage=0.,energy_j=0.,travel_m=0.,attempted=0,delivered=0,duplicate_attempts=0)
    rows=[dict(scenario=i,energy_budget_j=e,packet_cap=c,seed=s,policy=p,**values) for i in range(6) for e in (64000,70000) for c in (2,6) for s in seeds for p in policies]
    m=dict(origin="simulation",scenario_count=6,calibration_fcd_sha256="calibration",evaluation_fcd_sha256=list(map(str,range(6))),runs=len(rows),summary={f"{e}:{c}":{p:values for p in policies} for e in (64000,70000) for c in (2,6)})
    (tmp_path/"summary.json").write_text(json.dumps(m))
    def save():
        with (tmp_path/"metrics.csv").open("w") as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    save()
    assert resource_evidence(tmp_path,"calibration",adaptive)["paired"]["64000:2"]["independent_voi"]["loss"]["ties"]==6
    rows[0]["energy_j"]=130000;save()
    with pytest.raises(ValueError):resource_evidence(tmp_path,"calibration",adaptive)
