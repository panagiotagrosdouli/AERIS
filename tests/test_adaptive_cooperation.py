import pytest
from aeris.resource_cooperation import expected_repeat_gain,simulate,HOVER_J,MISS,ALARM
from aeris.capacity_voi import marginal

def test_expected_repeat_gain():
    p=.2;q=.8;t=(0.,1.);h=1;c=2.
    baseline=marginal(p,q,t,h,c,MISS,ALARM)
    assert baseline>0
    assert expected_repeat_gain(p,q,t,h,c,[])==pytest.approx(baseline)
    assert expected_repeat_gain(p,q,t,h,c,[(1.,0.)])==pytest.approx(baseline)
    assert expected_repeat_gain(p,q,t,h,c,[(1.,1.)])==pytest.approx(0.)
    assert expected_repeat_gain(p,q,t,h,c,[(1.,.4)])==pytest.approx(.6*baseline)

def test_adaptive_is_reproducible_and_bounded():
    points={"a":(0,0),"b":(80,0),"c":(160,0)}
    states={0:{"truth":{"a":1,"b":0,"c":0}},20:{"truth":{"a":1,"b":1,"c":0}},40:{"truth":{"a":0,"b":1,"c":1}},60:{"truth":{"a":0,"b":0,"c":1}}}
    budget=3*HOVER_J+500
    m,trace=simulate(points,states,(.1,.8),1,"adaptive_voi",budget,1,capacity=1)
    assert (m,trace)==simulate(points,states,(.1,.8),1,"adaptive_voi",budget,1,capacity=1)
    assert m["energy_j"]<=2*budget+1e-6
    assert m["delivered"]<=m["attempted"]
    assert m["oracle_regret"]>=0
    assert all(len(r["attempted_ids"])<=1 for r in trace)
    altered={**states,0:{"truth":{"a":0,"b":1,"c":1}}}
    _,other=simulate(points,altered,(.1,.8),1,"adaptive_voi",budget,1,capacity=1)
    assert [(r["xy_m"],r["attempted_ids"]) for r in trace[:2]]==[(r["xy_m"],r["attempted_ids"]) for r in other[:2]]
