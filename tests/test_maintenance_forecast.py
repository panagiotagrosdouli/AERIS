from datetime import date,timedelta
from aeris.maintenance_forecast import features,FEATURES

def test_features_use_only_past():
    start=date(2020,1,1)
    counts={start+timedelta(days=i):i for i in range(40)}
    rows=features(counts)
    assert len(rows)==12 and rows[0][0]==start+timedelta(days=28)
    assert rows[0][1][:4]==[27,21,14,0]
    assert len(rows[0][1])==len(FEATURES)
    assert rows[0][2]==28
    day=rows[0][0]
    counts[day]=999
    assert features(counts)[0][1]==rows[0][1]
