import pytest
from aeris.pareto import dominates,frontier,utility,vector

def test_pareto_ties_and_tradeoffs():
    vectors={"a":(1.,2.),"b":(2.,1.),"c":(2.,2.),"tie":(1.,2.)}
    assert frontier(vectors)==["a","b","tie"]
    assert dominates(vectors["a"],vectors["c"])
    assert not dominates(vectors["a"],vectors["tie"])
    with pytest.raises(ValueError):dominates((float("nan"),),(1.,))

def test_fixed_normalization():
    m={"loss":.5,"energy_j":128000,"coverage":.25,"attempted":112}
    assert vector(m)==(.5,128000,.75,112)
    assert utility(m,64000,2,(1,.1,.1,.05))==pytest.approx(.725)
