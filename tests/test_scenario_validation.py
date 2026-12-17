import pytest
from aeris.scenario_validation import prior_score,paired_differences

def test_prior():
    m=prior_score({0:{"truth":{"a":1,"b":0}},1:{"truth":{"a":0,"b":0}}})
    assert m["mean_brier"]==pytest.approx(.21)
    assert m["coverage"]==m["travel_m"]==0

def test_paired_groups():
    rows=[]
    for scenario,a,b in [(0,1,2),(1,4,2)]:
        for seed in (0,1):
            rows.extend([dict(scenario=scenario,seed=seed,policy="a",x=a),dict(scenario=scenario,seed=seed,policy="b",x=b)])
    assert paired_differences(rows,"a","b","x")["mean_difference"]==.5
    with pytest.raises(ValueError):paired_differences(rows[:-1],"a","b","x")
