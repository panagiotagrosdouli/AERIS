from aeris.mqtt_bridge import api_headers

def test_optional_bearer(monkeypatch):
    monkeypatch.delenv("AERIS_API_TOKEN",raising=False)
    assert "Authorization" not in api_headers()
    monkeypatch.setenv("AERIS_API_TOKEN","fixture")
    assert api_headers()["Authorization"]=="Bearer fixture"
