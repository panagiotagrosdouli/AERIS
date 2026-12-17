from aeris.ontario_forecast import load,match,errors
import pytest

def test_exact_matching_and_duplicates(tmp_path):
    p=tmp_path/"a.csv";q=tmp_path/"b.csv"
    header="Highway,DIR,FROM_Distance,TO_Distance,Pavement_Section_From,Pavement_Section_To,PCI,DMI,IRI,Pave_Type,FUNC_CLASS\n"
    p.write_text(header+"QEW,E,1.0,2,A,B,70,7,1.5,AC,FWY\nQEW,E,2,3,B,C,60,6,2,AC,FWY\nQEW,E,2,3,B,C,61,6,2,AC,FWY\n")
    q.write_text(header+"QEW,E,1,2.00,a,b,65,6,1.6,AC,FWY\nQEW,E,2,3,B,C,62,6,2,AC,FWY\n")
    a,c=load(p);b,d=load(q)
    pairs,m=match(a,b)
    assert c["ambiguous_keys"]==1 and m["matched"]==1
    assert pairs[0][1]["pci"]==70 and pairs[0][2]["pci"]==65
    assert errors([65],[70])["mae"]==5
