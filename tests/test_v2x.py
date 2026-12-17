import json
from aeris.v2x_scenario import analyze
def test_geometric_connectivity(tmp_path):
    (tmp_path/"manifest.json").write_text(json.dumps({"status":"completed"}))
    (tmp_path/"network.net.xml").write_text('<net><junction id="r" type="traffic_light" x="0" y="0"/></net>')
    (tmp_path/"trajectories.xml").write_text('<fcd-export><timestep time="0"><vehicle id="a" x="0" y="0"/><vehicle id="b" x="10" y="0"/><vehicle id="c" x="40" y="0"/></timestep></fcd-export>')
    m,_=analyze(tmp_path,[15,50])
    assert m["metrics"][0]["v2i_geometric_fraction"]==2/3
    assert m["metrics"][0]["v2v_geometric_fraction"]==2/3
    assert m["metrics"][1]["v2i_geometric_fraction"]==1
