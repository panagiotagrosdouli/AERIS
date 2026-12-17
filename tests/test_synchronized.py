import json
import pytest
from aeris.synchronized import synchronized

def test_exact_epochs(tmp_path):
    (tmp_path/"manifest.json").write_text(json.dumps({"origin":"simulation","source_fcd_sha256":"same","times_s":[2],"uavs":1}))
    (tmp_path/"summary.json").write_text('{"origin":"simulation"}')
    rows=[dict(seed=0,origin="simulation",policy=p,time_s=2,uav=0,xy_m=[1,2],observed_ids=["a"]) for p in ("active","nearest","fixed")]
    (tmp_path/"trace.jsonl").write_text("\n".join(map(json.dumps,rows)))
    t={"sha256":"same","frames":[[1,[]],[2,[]]]}
    assert synchronized(t,tmp_path)["epochs"]["2"]["active"][0]["xy"]==[1,2]
    with pytest.raises(ValueError):synchronized({"sha256":"bad","frames":t["frames"]},tmp_path)
    with pytest.raises(ValueError):synchronized({"sha256":"same","frames":[[1,[]]]},tmp_path)
