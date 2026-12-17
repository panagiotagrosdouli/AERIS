import json
import pytest
from aeris.replay import additional

def test_additional_source_match(tmp_path):
    p=tmp_path/"metrics.json"
    p.write_text(json.dumps({"origin":"simulation","source_fcd_sha256":"abc"}))
    assert additional({"sha256":"abc"},tmp_path)["connectivity"]["metrics"]["origin"]=="simulation"
    with pytest.raises(ValueError):additional({"sha256":"wrong"},tmp_path)
