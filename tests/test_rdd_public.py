from pathlib import Path
import zipfile
from aeris.rdd_public import select

def test_country_filter(tmp_path):
    p=tmp_path/"fixture.zip"
    xml="<annotation><size><width>100</width><height>100</height></size><object><name>D40</name><bndbox><xmin>10</xmin><ymin>10</ymin><xmax>20</xmax><ymax>20</ymax></bndbox></object></annotation>"
    with zipfile.ZipFile(p,"w") as z:
        for country in ("Czech","China_Drone"):
            z.writestr(country+"/train/images/fixture.jpg",country.encode())
            z.writestr(country+"/train/annotations/xmls/fixture.xml",xml)
    result=select(p,tmp_path/"selection",1,42,"Czech")
    assert result["stats"]["eligible"]==1
    assert result["selected"][0]["image"].startswith("Czech/")
