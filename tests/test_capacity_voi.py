import pytest
from aeris.capacity_voi import top_k,cutoffs,marginal,simulate

def test_capacity():
    p={"a":.9,"b":.8,"c":.01}
    assert top_k(p,1,5,1)=={"a"}
    assert top_k(p,3,5,1)=={"a","b"}
    assert cutoffs(p,1,5,1)==pytest.approx({"a":3.8,"b":4.4,"c":4.4})
    assert marginal(.2,.5,(0,1),1,0,5,1)==pytest.approx(0)
    assert marginal(.2,1,(0,1),1,0,5,1)==pytest.approx(.8)
    assert marginal(.2,1,(.1,.1),1,0,5,1)==pytest.approx(0)

def test_oracle_and_budget():
    points={"a":(0,0),"b":(80,0)}
    s={0:{"truth":{"a":1,"b":0}},20:{"truth":{"a":1,"b":1}},40:{"truth":{"a":0,"b":0}}}
    for p in ("capacity_voi","prior_only"):
        m=simulate(points,s,(.1,.7),1,p,1,1,budget=30)
        assert m["flags"]<=2 and m["oracle_regret"]>=0
        assert m["travel_m"]<=60+1e-8
