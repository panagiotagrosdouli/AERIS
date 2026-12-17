from aeris.ontario_temporal import header_mapping
from aeris.ontario_forecast import KEY,FIELDS
def test_header():
    row=["extra"]+[k.replace("_"," ").lower() for k in KEY+FIELDS]
    m=header_mapping(row)
    assert m["Highway"]==1 and m["PCI"]==7
    assert header_mapping(row+["PCI"]) is None
    assert header_mapping(["Highway"]) is None

def test_original_2021_header_alias():
    row=["SectionID","Highway ","DIR","FROM_Distance","TO_Distance","PCI","DMI","IRI","Pave_Type","Pavements_Section_From","Pavement_Section_To","FUNC_CLASS"]
    assert header_mapping(row)["Pavement_Section_From"]==9
    assert header_mapping(row+["Pavement_Section_From"]) is None
