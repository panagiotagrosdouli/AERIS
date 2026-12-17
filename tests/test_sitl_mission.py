import pytest
from aeris.sitl_mission import assert_isolation

def test_refuses_unisolated_environment(monkeypatch):
    monkeypatch.delenv("AERIS_SITL_ONLY",raising=False)
    with pytest.raises(RuntimeError):assert_isolation()
    monkeypatch.setenv("AERIS_SITL_ONLY","1")
    monkeypatch.setattr("os.listdir",lambda path:["lo","eth0"])
    with pytest.raises(RuntimeError):assert_isolation()
