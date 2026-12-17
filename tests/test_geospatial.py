import pytest
from aeris.geospatial import aligned_flight,flight_lonlat

def test_alignment():
    from pyproj import Transformer
    lat,lon=40.63,22.94
    origin=[lat,lon]
    crs="+proj=utm +zone=34 +datum=WGS84 +units=m +no_defs"
    x,y=Transformer.from_crs("EPSG:4326",crs,always_xy=True).transform(lon,lat)
    t={"manifest":{"osm_sha256":"same"},"sha256":"traffic","location":{"projParameter":crs,"netOffset":f"{-x},{-y}"}}
    f={"manifest":{"osm_sha256":"same","route":{"origin_latlon":origin,"points_xy":[[0,0],[100,0]]}},"frames":[[0,0,0,20],[1,100,0,20]],"sha256":"flight"}
    a=aligned_flight(t,f)
    assert a["frames"][0]==pytest.approx([0,0,0,20],abs=1e-6)
    assert 98<a["frames"][1][1]<102
    assert a["frames"][1][3]==20
    f["manifest"]["osm_sha256"]="different"
    with pytest.raises(ValueError):aligned_flight(t,f)
    assert flight_lonlat(0,0,origin)==(lon,lat)

def test_unknown_projection():
    t={"manifest":{"osm_sha256":"same"},"location":{"projParameter":"!"}}
    f={"manifest":{"osm_sha256":"same"}}
    with pytest.raises(ValueError):aligned_flight(t,f)
