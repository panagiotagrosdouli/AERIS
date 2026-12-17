from aeris.resource_cooperation import simulate,link_probability,HOVER_J

def test_constraints_and_determinism():
    points={"a":(0,0),"b":(80,0),"c":(160,0)}
    states={0:{"truth":{"a":1,"b":0,"c":0}},20:{"truth":{"a":1,"b":1,"c":0}},40:{"truth":{"a":0,"b":1,"c":1}},60:{"truth":{"a":0,"b":0,"c":1}}}
    for policy in ("cooperative_voi","independent_voi","cooperative_entropy","prior_only"):
        m,t=simulate(points,states,(.1,.8),1,policy,3*HOVER_J+500,1,capacity=1)
        assert (m,t)==simulate(points,states,(.1,.8),1,policy,3*HOVER_J+500,1,capacity=1)
        assert m["energy_j"]<=2*(3*HOVER_J+500)+1e-6
        assert m["delivered"]<=m["attempted"] and m["oracle_regret"]>=0
        assert all(len(r["attempted_ids"])<=1 for r in t)
        if policy.startswith("cooperative"):assert m["duplicate_attempts"]==0
        if policy=="prior_only":assert m["energy_j"]==m["attempted"]==0
    assert link_probability((0,0),[(0,0)])>link_probability((100,0),[(0,0)])
