import csv
from datetime import datetime,timedelta
from aeris.forecast import samples

def test_temporal_features(tmp_path):
    p=tmp_path/"fixture.csv"
    start=datetime(2020,1,1)
    with p.open("w",newline="") as f:
        w=csv.writer(f);w.writerow(["date_time","traffic_volume"])
        for i in range(200):w.writerow([(start+timedelta(hours=i)).isoformat(),i])
        w.writerow([start.isoformat(),0])
    rows,counts=samples(p)
    assert counts["usable_samples"]==32
    assert rows[0][1][:4]==[167,166,144,0]
    assert rows[0][2]==168
