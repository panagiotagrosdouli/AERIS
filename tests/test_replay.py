import json
from aeris.replay import traffic,forecast,build
def test_replay_reads_artifacts(tmp_path):
    t=tmp_path/"traffic";t.mkdir()
    (t/"trajectories.xml").write_text('<fcd-export><timestep time="0"><vehicle id="v" x="1" y="2" speed="3"/></timestep></fcd-export>')
    (t/"network.net.xml").write_text('<net><edge><lane shape="0,0 5,5"/></edge></net>')
    (t/"metrics.json").write_text(json.dumps({"origin":"simulation","completed_trips":1}))
    (t/"manifest.json").write_text(json.dumps({"status":"completed"}))
    f=tmp_path/"forecast";f.mkdir()
    (f/"predictions.csv").write_text("target_time,actual,ridge,persistence,previous_day\n2020-01-01T00:00:00,10,9,8,7\n")
    (f/"metrics.json").write_text(json.dumps({"origin":"evaluation on observed counts","test_samples":1}))
    assert traffic(t)["frames"]==[[0, [["v",1,2,3]]]]
    assert forecast(f)["series"][0][1:]==[10,9,8,7]
    out=build(t,f,tmp_path/"replay.html")
    assert "__AERIS_PAYLOAD__" not in out.read_text()
