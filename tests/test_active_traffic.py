import json
from aeris.active_traffic import snapshots,run

def test_actual_snapshot_logic(tmp_path):
    p=tmp_path/"fixture";p.mkdir()
    (p/"manifest.json").write_text(json.dumps({"status":"completed"}))
    (p/"network.net.xml").write_text('<net><junction id="a" type="traffic_light" x="0" y="0"/><junction id="b" type="traffic_light" x="100" y="0"/></net>')
    (p/"trajectories.xml").write_text('<fcd-export><timestep time="2"><vehicle id="x" x="5" y="0" speed="0"/><vehicle id="y" x="100" y="0" speed="4"/></timestep></fcd-export>')
    points,labels,_=snapshots(p,[2],25)
    assert labels[2]["truth"]=={"a":1,"b":0}
    result=run(p,tmp_path/"output",[2],2,1,3,200,25,.9,.9)
    assert result["runs"]==6
    assert result["snapshot_positive_counts"]=={"2.0":1}
    trace=json.loads((tmp_path/"output/trace.jsonl").read_text().splitlines()[0])
    assert "x_m" in trace and "lat" not in trace
