from aeris.ontario_temporal import header_mapping
from aeris.ontario_forecast import KEY,FIELDS
def test_header():
    row=["extra"]+[k.replace("_"," ").lower() for k in KEY+FIELDS]
    m=header_mapping(row)
    assert m["Highway"]==1 and m["PCI"]==7
    assert header_mapping(row+["PCI"]) is None
    assert header_mapping(["Highway"]) is None
