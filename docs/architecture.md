# Architecture and acceptance gates

OSM geometry -> SQLite road registry; externally supplied sensor observations -> validated event store -> Bayesian posterior and entropy -> inspection target ranking -> dashboard / API. Optional vision inference produces separate JSONL evidence, pending georegistration and calibration.

No field performance claims until independent measurements are collected. Unit-test fixtures are synthetic and never inserted into the application database.

## Research validation
- Define a specific hazard class and ground truth; measure detection precision/recall, mAP for bounding boxes, calibration (Brier score and reliability diagram), localization error and timestamp synchronization.
- Compare entropy-based target selection to nearest-first and fixed patrol under matched travel/energy budgets; report multiple seeds or field repetitions, uncertainty intervals, and failures.
- Account for correlated sensors, occlusion, stale measurements, road topology, time-dependent hazards and sensor reliability.
- Document datasets, licenses, train/test splits and reproducible model weights.

## Integration gates (not implemented)
1. Dataset and calibrated road defect detector, traffic tracking and camera georegistration. Gate: held-out real data metrics.
2. MQTT telemetry with authenticated sources, event provenance and time synchronization. Gate: measured packet loss and reconnect tests.
3. Drone integration via ROS 2/MAVLink, SITL first; geofencing, authorization, obstacle avoidance, operator override. Gate: supervised authorized field trials.
4. SUMO traffic integration and 3D geospatial twin; distinguish simulated and observed data. Gate: independent geospatial/traffic validation.
5. V2X gateway using a documented standard and an authorized test environment. Gate: interoperability and latency tests; no public alerts from unvalidated evidence.
6. Maintenance workflow with inspection verification and cost/severity models; no automatic safety decisions.
7. Production deployment: authentication/authorization, TLS, backups, audit trails, data retention and privacy review.

## Prior work
Related public research includes Active Perception (Bajcsy, 1988), Revisiting Active Perception (Bajcsy et al., 2018), and the European iDriving project (https://cordis.europa.eu/project/id/101147004). AERIS is an independent implementation, not affiliated with these works. Novelty is not yet established.
