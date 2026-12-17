from aeris.pavement_voi import simulate

def test_observation_budget_and_oracle():
    p={"a":.4,"b":.3,"c":.1}
    y={"a":0,"b":1,"c":1}
    for policy in ("decision_voi","entropy","risk","random","prior_only"):
        m,t=simulate(p,y,1,policy,.8,2,1)
        assert len(t)==len(set(t))==m["inspections"]
        assert m["flags"]<=1 and m["oracle_regret_per_section"]>=0
        assert m["inspections"]==(0 if policy=="prior_only" else 2)
        assert (m,t)==simulate(p,y,1,policy,.8,2,1)

def test_first_choice_no_label_leak():
    p={"a":.4,"b":.3,"c":.1}
    a,t=simulate(p,{"a":0,"b":1,"c":1},1,"decision_voi",.8,1,1)
    b,u=simulate(p,{"a":1,"b":0,"c":0},1,"decision_voi",.8,1,1)
    assert t==u
