# AERIS — Autonomous Environmental and Road Intelligence System

Independent research software for infrastructure monitoring and active perception. No generated live feeds, no claimed field experiments. The system starts empty until real data is imported.

## Quick start (Python 3.11+)

```bash
python -m venv .venv
# activate the environment for your OS
pip install -r requirements.txt
uvicorn aeris.api:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 for the dashboard and /docs for API documentation.

Import actual road geometry (example bbox in Thessaloniki; adjust to your study area):
```bash
python -m aeris.osm 40.625 22.935 40.635 22.95
```
Requires internet and a reachable Overpass instance. OpenStreetMap data © OpenStreetMap contributors, ODbL: https://www.openstreetmap.org/copyright. Road segments are adjacent node pairs, not entire streets.

Submit a real observation via POST /observations in Swagger UI, using a road ID from GET /roads and a unique event ID. Supply your actual sensor timestamp, source, binary finding and independently estimated sensor sensitivity/specificity. Do not treat example schemas as data. Observations must be submitted chronologically per road. The hazard variable is an abstract binary condition; use a single consistent hazard definition per database. Posterior estimates assume conditional independence and a static latent condition; correlated observations and changing hazards need a stronger model.

POST /plan takes a current latitude/longitude and maximum distance (meters); returns a ranked inspection target based on expected entropy reduction and distance. It is not a flight path or a navigation command.

Optional real video inference: pip install -r requirements-vision.txt, then python -m aeris.vision --video /path/to/recording.mp4 --model /path/to/weights.pt --output detections.jsonl. No bundled model or dataset; use authorized, appropriately licensed weights and video. Generic object detections are not pothole detections or unique vehicle counts. Outputs are actual model results with frame index and video-relative time, not geolocated findings.

## Tests
```bash
pip install -r requirements-dev.txt
pytest -q
```

## Current scope
- OSM geometry import, persistent evidence, Bayesian fusion, entropy-based inspection target ranking, local dashboard, and optional video inference.
- Not yet validated against field data; no live drone, V2X network, 3D twin, automatic pothole model, or production authentication. Local-only API. Do not use for road safety decisions or flight control.
- The dashboard reports model posterior estimates, not calibrated risk of accidents. Unknown areas remain visible as unknown.
- The SQLite database and recordings are excluded from Git. Do not publish identifying footage or telemetry without permission.

See [architecture and validation roadmap](docs/architecture.md).
