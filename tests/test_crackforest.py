from aeris.crackforest import measure

def test_pixel_metrics():
    m=measure(3,1,1,5)
    assert m["f1"]==.75 and m["crack_iou"]==.6
    assert measure(0,0,0,10)["f1"]==0
