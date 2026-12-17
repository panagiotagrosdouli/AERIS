from aeris.coverage_study import select_weight
from aeris.dynamic_perception import simulate

def test_selection():
    def m(c,b):return {"coverage":{"mean":c},"mean_brier":{"mean":b}}
    assert select_weight({0:m(.2,.01),1:m(.6,.05),3:m(.7,.07)})==(1,True)
    assert select_weight({0:m(.2,.01),1:m(.4,.05)})==(1,False)

def test_zero_bonus_equivalence():
    points={"a":(0,0),"b":(80,0),"c":(160,0)}
    states={0:{"truth":{"a":1,"b":0,"c":0}},20:{"truth":{"a":0,"b":1,"c":0}}}
    a,ta=simulate(points,states,42,"active")
    b,tb=simulate(points,states,42,"coverage_active",coverage_weight=0)
    assert ta==tb
    assert {k:v for k,v in a.items() if k!="policy"}=={k:v for k,v in b.items() if k!="policy"}
    c,tc=simulate(points,states,42,"coverage_active",coverage_weight=1,budget=50)
    assert 0<=c["coverage"]<=1
    assert all(sum(x["travel_m"] for x in tc if x["uav"]==u)<=50+1e-8 for u in (0,1))
