import pytest
from aeris.decision_perception import forecast,fit_transition,voi,risk,simulate

def test_voi():
    assert voi(.2,.5,(0,1),1,5,1)==pytest.approx(0)
    assert voi(.2,1,(0,1),1,5,1)==pytest.approx(risk(.2,5,1))
    assert voi(.2,1,(.1,.1),1,5,1)==pytest.approx(0)
    assert forecast(.5,(.1,.8),1)==pytest.approx(.45)
    assert fit_transition({0:{"truth":{"a":0,"b":1}},1:{"truth":{"a":1,"b":1}}})==pytest.approx((2/3,2/3))

def test_simulation_budget_and_no_future_leak():
    points={"a":(0,0),"b":(80,0)}
    s={0:{"truth":{"a":0,"b":1}},20:{"truth":{"a":1,"b":0}},40:{"truth":{"a":0,"b":0}}}
    m,t=simulate(points,s,(.1,.7),1,"predictive_voi",1,5,budget=30)
    s[40]["truth"]={"a":1,"b":1}
    n,u=simulate(points,s,(.1,.7),1,"predictive_voi",1,5,budget=30)
    assert t==u
    assert m["travel_m"]<=60+1e-8
    assert m["decisions"]==4
    z,_=simulate(points,s,(.1,.7),1,"prior_only",1,5)
    assert z["travel_m"]==z["coverage"]==0
