import json
import pytest
from aeris.replay import reconstruction_summary,telemetry_summary

def test_colmap_artifact(tmp_path):
    (tmp_path/"metrics.json").write_text(json.dumps({"origin":"photogrammetry from real photographs","input_images":3,"models":[{"text":"I log Registered images: 3\nPoints: 10\nObservations: 24\nMean track length: 2.4\nMean reprojection error: 0.4px"}]}))
    (tmp_path/"manifest.json").write_text('{"status":"completed"}')
    (tmp_path/"source.json").write_text('{"origin":"fixture"}')
    m=reconstruction_summary(tmp_path)["metrics"]["models"][0]
    assert m["registered_images"]==3 and m["points"]==10 and m["reprojection_error_px"]==.4
    (tmp_path/"manifest.json").write_text('{"status":"failed"}')
    with pytest.raises(ValueError):reconstruction_summary(tmp_path)

def test_px4_artifact(tmp_path):
    p=tmp_path/"metrics.json"
    m={"origin":"sitl","completed":True,"counts":{"HEARTBEAT":3,"ATTITUDE":20,"LOCAL_POSITION_NED":4},"px4_sources":[[1,1]],"wall_duration_s":3,"limitations":"fixture"}
    p.write_text(json.dumps(m))
    assert telemetry_summary(tmp_path)["metrics"]["total_messages"]==27
    m["completed"]=False
    p.write_text(json.dumps(m))
    with pytest.raises(ValueError):telemetry_summary(tmp_path)
