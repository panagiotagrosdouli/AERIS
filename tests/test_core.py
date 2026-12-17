import pytest
from aeris.core import entropy,update,information_gain,distance_m

def test_entropy():
    assert entropy(.5)==1
    assert entropy(0)==entropy(1)==0

def test_bayes():
    assert update(.5,True,.9,.9)==pytest.approx(.9)
    assert update(.5,False,.9,.9)==pytest.approx(.1)

def test_gain():
    assert information_gain(.5,.9,.9)>information_gain(.99,.9,.9)
    assert information_gain(.5,.5,.5)==pytest.approx(0)

def test_distance():
    assert distance_m((0,0),(0,0))==0
    assert distance_m((0,0),(0,1))==pytest.approx(111195,rel=.001)
