# Reproducible experiments — observed vs simulated

AERIS never invents field measurements. Simulation produces model outputs, not field observations. Unit tests use small, explicitly synthetic fixtures, never application data.

## 1. Multi-UAV active inspection on real road geometry
Import a region using aeris.osm. Collect or obtain independently verified binary hazard labels on those exact road IDs, including verified negatives, in a CSV with header `road_id,hazard,source`. A source should identify the survey/annotation record and date. Do not equate unlabeled roads with negatives; only labeled roads are included. Specify measured or explicitly hypothesized sensor sensitivity/specificity and document their origin. No example fabricated label rows are shipped.

```bash
python -m aeris.benchmark --db aeris.db --labels verified_labels.csv --out runs/inspection-01 --start 40.625 22.935 --sensitivity 0.90 --specificity 0.90 --calibration-source "hypothetical sensitivity analysis; replace with calibration evidence" --uavs 2 --steps 30 --budget-m 2000 --seeds 20
```

The example numerical settings are assumptions, not measurements. Policies share seeds, starting point, per-UAV travel budget and observation cap. Active maximizes expected entropy gain minus normalized distance; nearest-first visits unobserved segments first; fixed follows sorted identifiers. Output includes exact input snapshot, provenance, per-observation trace, metrics CSV and means/sample SD. No live database writes. F1 counts unobserved positive roads as missed; coverage and Brier include all labeled roads. Repeat with multiple sensor assumptions and budgets. This is a centralized sequential dispatch abstraction, not parallel flight physics, collision avoidance, battery simulation or field evidence.

## 2. SUMO traffic simulation
Install Eclipse SUMO (https://eclipse.dev/sumo/). Obtain an OSM XML extract from https://www.openstreetmap.org/export or https://download.geofabrik.de/ and prepare a SUMO route file matching the generated network. Use measured/calibrated origin-destination demand when available; otherwise explicitly identify scenario demand as hypothetical. No fake live traffic is included.

```bash
python -m aeris.traffic --osm region.osm --routes demand.rou.xml --out runs/traffic-01 --seed 42 --end 3600 --demand-origin "document source, date and calibration here"
```

The wrapper executes real netconvert and SUMO binaries, saves engine logs, FCD trajectories, trip/summary XML, input checksums, version, and computed metrics. Unfinished trips are excluded from mean completed-trip statistics; inspect summary counts. Route file generation and demand calibration are prerequisites, not automated or claimed complete. OSM attribution: © OpenStreetMap contributors (ODbL), https://www.openstreetmap.org/copyright.

## 3. RDD2022 real road-damage images
Official source: https://github.com/sekilab/RoadDamageDetector (RDD2022). Paper: https://arxiv.org/abs/2209.08538. Review original license and dataset terms. Download the authorized dataset separately; keep original data and derived labels outside Git. Prepare geographically disjoint train and validation directories (each containing images/ and annotations/xmls/ with verified VOC XMLs); retain a separate held-out test set. Exact duplicate images are rejected but near duplicates are not checked automatically. Unknown annotation classes are rejected for review, not silently mapped.

```bash
pip install -r requirements-vision.txt
python -m aeris.rdd prepare --train data/train --val data/val --out data/rdd-yolo
python -m aeris.rdd train --data data/rdd-yolo/data.yaml --weights /path/to/authorized/pretrained.pt --out runs/rdd-01 --device 0 --epochs 50
```

Use CPU if no compatible GPU. Outputs are produced only by actual training. No model weights, training results or mAP claims are bundled. Do not assume RDD photos have precise geographic labels: they cannot substitute for verified road-ID ground truth. Evaluation on an independent test set, georegistration and calibration are separate work.

## Pending physical integrations
PX4/Gazebo or ROS 2 high-fidelity flight simulation, 3D reconstruction from calibrated images, live V2X, production security and field validation require separate integration and acceptance tests. The code here is not certified for navigation or road safety.
