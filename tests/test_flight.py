import math
from aeris.flight import route,clamp_norm

def test_route_fixture(tmp_path):
    p=tmp_path/"fixture.osm"
    p.write_text('<osm><node id="1" lat="40" lon="23"/><node id="2" lat="40.002" lon="23"/><way id="4"><nd ref="1"/><nd ref="2"/><tag k="highway" v="residential"/></way></osm>')
    r=route(p,100)
    assert r["way_id"]=="4"
    assert abs(r["route_length_m"]-100)<1e-8
    assert abs(math.dist(*r["points_xy"])-100)<1e-8
    assert clamp_norm([3,4],5)==[3,4]
    assert clamp_norm([3,4],2)==[1.2000000000000002,1.6]
