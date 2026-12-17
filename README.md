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

## Additional integration interfaces

- GET /roads.geojson exports observed road state and actual OSM geometry for use in GIS. This is a 2D geospatial twin, not a 3D reconstruction.
- POST /maintenance creates a human-reviewed maintenance task for a registered road; GET /maintenance lists it, PATCH /maintenance/{id} records permitted status transitions. Use Swagger UI. This is a local task register, not an external maintenance dispatch service.
- MQTT: install requirements-integrations.txt; set AERIS_MQTT_HOST, AERIS_MQTT_USERNAME and AERIS_MQTT_PASSWORD in your environment; optionally AERIS_MQTT_CA points to a trusted CA file. Run python -m aeris.mqtt_bridge. The bridge subscribes to aeris/observations on port 8883 (TLS) and forwards actual observation JSON matching POST /observations to the local API. Requires a configured broker and publisher. Rejected messages are logged; no durable retry queue yet.
- MAVLink: python -m aeris.mavlink_capture --connection udpin:127.0.0.1:14550 --output telemetry.jsonl --seconds 60. Requires an actual telemetry source (or explicitly labeled SITL), captures received GLOBAL_POSITION_INT and HEARTBEAT only, sends no vehicle commands. Connection is read-only at the application layer, not a secure telemetry transport. Use an authorized local link. Files may contain sensitive positions; protect them.
- Docker: docker compose up --build; the API binds to localhost only, stores SQLite on a named volume. Import OSM inside the running container with docker compose exec aeris python -m aeris.osm SOUTH WEST NORTH EAST. Not production-hardened.

These integrations require external inputs and have not yet been field-tested. No live V2X transmission, autonomous drone control, or 3D reconstruction is implemented.

## Reproducible simulations and real dataset training

See [experiment instructions](docs/experiments.md). The multi-UAV benchmark uses real imported geometry plus externally supplied verified road labels; only the sensor observations are simulated. It compares three policies under matching per-UAV budgets. The SUMO wrapper executes actual traffic simulation with explicit demand and saves trajectories and provenance. The RDD2022 pipeline converts genuine VOC annotations and trains an actual detector with user-provided weights. Nothing is presented as field evidence. No external dataset, simulator execution, or training run is claimed until it has actually completed.

### Additional real-input tools

Fetch a small OSM XML extract with provenance: `python -m aeris.osm_extract 40.625 22.935 40.635 22.95 --out data/thessaloniki.osm`. Install SUMO and its tools, then run `python -m aeris.sumo_scenario --osm data/thessaloniki.osm --out runs/traffic-scenario --period 3` (set SUMO_HOME). The departure period is explicitly hypothetical; use the traffic runner with externally measured demand for calibrated experiments. No scenario result is a field measurement.

For actual sparse 3D reconstruction, install a compatible COLMAP version (CLI SiftExtraction/SiftMatching options, e.g. COLMAP 3.9) and run `python -m aeris.reconstruction --images data/authorized-photos --out runs/reconstruction --cpu`. Requires overlapping real photos, produces sparse PLY point clouds and logs only after successful reconstruction. No georegistration, metric scale, dense surface, or full digital twin is claimed.

## Public-data research workflow

The [research workflow](.github/workflows/research.yml) runs two independent jobs: one-hour-ahead forecasting on the official UCI Metro Interstate Traffic Volume data (actual Minnesota I-94 observed hourly counts, DOI 10.24432/C5X60B), and actual SUMO execution on an OSM extract of Thessaloniki with explicitly hypothetical demand. Use Actions > Public data research experiments > Run workflow to reproduce. Download artifacts for manifests, predictions, metrics and simulator trajectories. No results are claimed if a job fails. The forecast does not predict Thessaloniki traffic; site-specific validation is required.

Local forecasting: `pip install -r requirements-research.txt`, then `python -m aeris.forecast --out runs/uci-traffic`. Uses chronological 80/20 holdout, fixed ridge regression, observed lags, persistence and previous-day baselines. No random train/test split or future weather features. Ambiguous duplicate hours are dropped.

## UAV physics simulation

Install `pip install -r requirements-flight.txt` and execute `python -m aeris.flight --osm data/thessaloniki.osm --out runs/flight`. Uses a real OSM road polyline and PyBullet's physics integration with an ideal bounded thrust vector, explicit gravity and a velocity/position controller. The route and all model assumptions are archived; trajectory and metrics come from simulator execution. Starts airborne at a scenario altitude. No motor dynamics, attitude model, PX4, obstacles, geofencing, wind, or battery model; never use the output as a flight plan. The flight workflow consumes the OSM artifact from the public data research workflow, if available. See Actions for actual run status.

## Archived research console

The [dashboard workflow](.github/workflows/dashboard.yml) builds a standalone HTML from the archived artifacts of research run 50012052843 and, if available and completed, UAV run 50012568594. It uses recorded SUMO FCD samples, actual held-out predictions and actual PyBullet samples. Playback speeds change display time only; missing physics results are explicitly marked. The UAV view is an interactive 3D projection of its local coordinates, separate from SUMO's coordinate frame, not a georegistered city reconstruction. No browser libraries or network calls are required to view the generated file.

Download the `aeris-research-dashboard` artifact from Actions, unzip, open dashboard.html in a browser. To serve it alongside the local API, place it at runs/dashboard.html (or set AERIS_REPORT to its path) and open /research. For a different run, download its artifacts, then use `python -m aeris.replay --traffic path/to/sumo-artifact --forecast path/to/forecast-artifact --flight path/to/flight-artifact --out runs/dashboard.html` (omit --flight if unavailable). Never ingest simulation output into the field database. The report retains manifest and input hashes. Archived experiment data and actual field records are separate.

The UAV dependency lock includes NumPy 1.x for PyBullet 3.2.7. The UAV workflow can also be started manually or by a flight code/dependency change; the dashboard rebuilds from that run when it completes. The dashboard workflow performs a Chromium playback acceptance test and archives a screenshot alongside the HTML when successful.

## Real road-damage detector development experiment
The vision workflow downloads the original RDD2022 Czech and China Drone archives from the authors' official links (DOI 10.6084/m9.figshare.21431547.v1), samples 192 and 96 annotated images respectively with a fixed seed, trains a pretrained YOLOv8n for three epochs on CPU, and evaluates on the separate aerial domain. Unsupported/invalid annotations are excluded and logged. This is a bounded cross-domain development experiment, not final held-out test performance or a field deployment. The workflow retains source hashes, image selection and actual metrics; it does not redistribute source images or weights. Dataset citation: Arya et al., Geoscience Data Journal 11(4), 846–862 (2024), DOI 10.1002/gdj3.260. Ultralytics licensing applies; review before distribution. Local: install requirements-vision.txt, then python -m aeris.rdd_public --out runs/rdd-public.

## V2X geometry scenario
The connectivity workflow evaluates hypothetical roadside units at SUMO traffic-light junctions over actual archived SUMO positions at 50/100/200 m ranges. Outputs are geometric coverage fractions and time series, not delivered packets or actual radio performance. No standard-compliant V2X gateway or real installations are claimed. Reproduce: python -m aeris.v2x_scenario --traffic path/to/sumo-artifact --out runs/connectivity.

## Observed maintenance demand and portable inference

The maintenance workflow queries NYC Open Data's 311 service requests (https://data.cityofnewyork.us/d/erm2-nwe9), aggregating by day only records whose descriptor contains POTHOLE, 2022–2025. It predicts next-day report counts with lagged counts and calendar features, holding out all of 2025 chronologically. It compares Ridge with prior-day and prior-week baselines. Reports are not unique road defects, physical deterioration or repair outcomes; this is a workload forecast, not a pavement lifetime model. A separate pavement deterioration model would need longitudinal condition and maintenance measurements such as FHWA LTPP (https://infopave.fhwa.dot.gov/).

The fitted linear model is exported to a real ONNX graph, numerically checked on every held-out sample using ONNX Runtime CPU and timed on the runner. The artifact includes the portable model, source query/checksum, predictions, and measured metrics. It is not a hardware-specific edge deployment. Local: install requirements-edge.txt, then python -m aeris.maintenance_forecast --out runs/maintenance.

## Active perception on archived SUMO traffic

The active-traffic workflow uses actual SUMO FCD samples at 300, 600 and 899 simulated seconds, and actual network traffic-light junction coordinates. A positive target is a junction within 25 m of a vehicle stopped at that instant (including ordinary red-light stops); this is a simulation-derived proxy, not a hazard or road defect. Fixed, nearest and information-gain policies receive the same assumed binary-sensor reliability, start, travel cap, seeds and observation budget. Local: python -m aeris.active_traffic --traffic path/to/sumo-artifact --out runs/active-traffic. The experiment is snapshot-based; no evolving traffic or camera visibility model is claimed.

## PX4/Gazebo SITL smoke test

The [PX4 workflow](.github/workflows/px4.yml) attempts the official documented PX4 Gazebo latest container (resolved image ID and digest recorded) (https://docs.px4.io/main/en/simulation/px4_sitl_prebuilt_packages), records the resolved digest, starts the x500 in headless mode, and collects actual MAVLink heartbeat, attitude and local position messages. The simulator has no external network and the probe shares only its isolated network namespace. The probe sends no arm, takeoff, mission, or control commands. No ports/devices are exposed. A failed startup or missing telemetry is reported as a failed test, not a flight result. This checks SITL integration in the default Gazebo world, not autonomous flight over a reconstructed city.

The original country download returned HTTP 403 in the first vision run. The downloader now also attempts the authors' official Figshare v1 repository, with a bounded full-archive fallback, country filtering and provenance checks. If neither source is accessible, provide original local country ZIPs with --czech-archive and --china-drone-archive. A failed download is not a training result.

The initial SITL run failed because the v1.17.0 Docker tag was unavailable. The workflow now resolves the official documented latest tag, records the digest and executes that exact local image ID. Successful telemetry still needs verification.

PX4 retry: the documented image could be pulled but the telemetry probe could not write its bind-mounted output. The probe now runs as the runner's UID/GID, retaining the isolated network and receive-only restrictions. A separate official Figshare inventory workflow records the versioned file names and IDs to diagnose the RDD2022 download issue without guessing filenames.

## Expanded archived console and photogrammetry

The archived dashboard now reads completed V2X, Active Perception and NYC maintenance/ONNX result artifacts directly, checks the SUMO trajectory hash before combining traffic-based results, and retains the source metrics. The COLMAP public experiment downloads a real official sample archive (https://colmap.github.io/datasets.html), uses 32 South Building photos for sparse structure-from-motion and archives actual reconstruction analysis. This is a building benchmark, not a Thessaloniki road reconstruction. Original photos and derived point clouds are kept out of public CI artifacts pending dataset redistribution review. The experiment is not considered completed until the workflow succeeds.

The official Figshare inventory identified file 38030910, RDD2022_released_through_CRDDC2022.zip (13,264,172,619 bytes). The vision pipeline now attempts bounded seekable HTTP Range access to the original archive, preserving original selected-image/annotation hashes and published archive MD5 without claiming to have verified the entire archive. It refuses servers that return an unrestricted full response and caps actual range transfers at 950 MB. If unavailable, use authorized local country archives. A partial archive is never presented as a fully verified download.

## v1.0 release candidate and web publication

See the [technical evaluation](docs/technical-report.md) for verified metrics, direct run links, limitations and data attribution. For public hosting, enable GitHub Pages in repository Settings > Pages > Source > GitHub Actions, then run **Publish archived AERIS dashboard** from Actions. This manual workflow rebuilds the read-only dashboard from the six fixed verified artifacts and browser-tests it before deployment. No local API, field database, credentials, actual device telemetry, or raw personal records are published. Hosting is not enabled by committing the workflow alone. Actions artifacts may expire; rerun the experiments and update the run IDs if required.

## Isolated autonomous mission acceptance test

The new Gazebo mission workflow starts the same official x500 SITL image and a pinned MAVSDK client in its loopback-only namespace. A fixed small 5 m square at 5 m relative height is used solely in the default simulator world. It waits for health, verifies each waypoint via received local-position telemetry, and requires landing and disarm confirmation. Outputs are raw telemetry, waypoint errors and logs. No real hardware, external network or user-supplied route is accepted. A failed stage is recorded, never counted as a successful mission. The workflow is not a real-world flight controller.

RDD2022 remains blocked: even the official partial-range endpoint returned HTTP 403. Use the original local country archives with the documented flags if you can obtain them through the authors' authorized download channels.

The COLMAP South Building benchmark completed with 32/32 registered images, 16,537 sparse points and 0.452703 px mean reprojection error. The dashboard can now display validated COLMAP and receive-only PX4 SITL summaries from their archived artifacts (`--colmap` and `--px4`). These are summary metrics, not raw telemetry, photos or a georeferenced road reconstruction.

## Dynamic sensing and V2I queue model

The dynamic experiment uses 30 sequential archived SUMO snapshots (300–880 s, every 20 s), distance-dependent sensor quality, posterior persistence/decay, multi-target observations and a shared finite travel budget. The stop-at-junction proxy remains a simulated condition, not a physical defect or safety incident. No occlusion, calibrated vision model or flight dynamics are asserted. Compare active, nearest and fixed under identical assumptions and report all outcomes. The packet experiment generates one modeled packet per vehicle sample, queues it at the nearest hypothetical roadside unit, applies a distance-dependent loss probability and deadline, and records actual simulated delivery and delay for three bitrates and five seeds. It is not a standards-based MAC/PHY simulation or radio validation. Both consume the same archived SUMO input and record its hash. See Actions for actual outcomes.

## Optional local API access control

Set AERIS_API_TOKEN to a strong random secret before starting the API to require Authorization: Bearer <token> for all endpoints except /health. Do not commit the token, send it over untrusted HTTP or expose the local API publicly. The MQTT bridge attaches this header when AERIS_API_TOKEN is set in its environment. The local browser dashboard does not yet attach it; use authenticated API clients in token mode. Default remains localhost development without token. This is a shared-token gate, not multi-user authorization, TLS, a reverse proxy or production security. Public static Pages remains independent.

## Non-commercial real crack segmentation benchmark

The CrackForest workflow uses the original authors' dataset at https://github.com/cuilimeng/CrackForest-dataset pinned to commit ed57c2d96754e6c7d105805cd29aeeb3a799f267. License: non-commercial research only. Cite Shi et al., Automatic road crack detection using random structured forests, IEEE T-ITS (2016), and Cui et al., Pavement Distress Detection Using Random Decision Forests (2015). The predeclared exclusion of image 042 and label policy (1 background, 2 crack, ignore 3/4) follow the documented limitations in https://doi.org/10.3390/s20092557. The workflow fits a random forest on sampled pixels from 82 actual training images and evaluates 35 separate actual test images against original masks, comparing a fixed dark threshold. It archives metrics and source hashes only, not dataset images or trained weights. Not YOLO or pothole detection; no commercial use of this dataset. RDD2022 remains separate and blocked pending authorized access.

## Coverage-aware active perception study

Adds a novelty term weighted by distance-dependent sensing quality and inverse visit count to the existing information-gain objective. The study compares six weights in an earlier temporal window and selects the lowest Brier score among weights meeting 50% average coverage, or the largest coverage if none qualify. It evaluates the selected policy and three baselines in a later disjoint window with new random seeds. The earlier full experiment already examined the same SUMO scenario, so this is exploratory temporal evaluation, not independent validation. No guarantee that the coverage target is met in the later window. All candidates, selection criteria and evaluation metrics are archived. Run python -m aeris.coverage_study --traffic path/to/sumo-artifact --out runs/coverage.

## Unified geospatial replay

Install requirements-replay.txt before building a report with flight artifacts. The replay now transforms the original PyBullet east/north coordinates back to longitude/latitude using the flight manifest's exact local approximation, then projects them into the SUMO network CRS and applies its netOffset. Identical source OSM checksums are required. The dashboard overlays recorded UAV trajectory, road geometry, archived simulated vehicles and hypothetical RSUs on one canvas with independent UAV/traffic time controls. These are independently executed simulations, not synchronized co-simulation; altitude remains relative to flat simulated ground. No actual drone position or installed RSU is implied. Unknown SUMO projections fail explicitly.

## U-Net crack segmentation and synchronized decision replay

The U-Net workflow uses the same original non-commercial CrackForest dataset and 35 previously examined development evaluation images as the Random Forest benchmark. It splits the original 82 training images into 65 fit / 17 validation; chooses epoch and probability threshold only on validation, and evaluates on original-size masks (classes 3/4 ignored). Eight CPU epochs, 240×160 inputs, weighted BCE and Dice loss, small U-Net from scratch. No raw photos, masks or learned weights are redistributed. This is exploratory comparison, not a fresh independent test or a pothole detector.

The dashboard now also accepts --dynamic path/to/dynamic-perception-packet-results. It validates the exact archived FCD hash and epoch completeness and overlays the actual recorded planner positions at their matching SUMO sample times, for seed 0 and three policies. No interpolated motion or physical coupling is asserted. The separate physics trajectory still has its own clock. The browser test exercises epoch navigation and policy selection.

## Frozen-policy multi-scenario validation

The new workflow executes six fresh SUMO demand realizations on the same archived OSM geometry (seeds 101–106, departure intervals 4/8/12 s). It freezes the previously selected coverage weight 1.0 and all other sensing parameters, uses ten new sensor seeds per scenario, compares four policies and a constant prior-only baseline, and archives 300 evaluations with per-scenario paired differences and manifests. No retuning on the new scenarios. This is validation on new simulation realizations of one map, not independent geography or real-world traffic. Scenario summaries, not individual observations, are the appropriate unit for cross-scenario comparisons. The prior baseline measures whether sensing adds predictive value; its zero coverage and movement are intentional. See Actions for actual outcomes.

## Evidence audit in archived console

The new dashboard reads the complete multi-scenario CSV and verifies the design grid, scenario IDs, metric ranges, and reported means. It computes paired differences across six scenario means (averaging sensor seeds within each scenario), sign counts and leave-one-scenario-out ranges. These ranges are descriptive sensitivity checks, not confidence intervals. It also checks that Random Forest and U-Net used identical evaluation image and mask hashes and that U-Net train/validation partitions reconstruct the original training set. Only aggregate metrics are published, not research-only photos or model weights. The builder accepts --validation, --rf and --unet, and the archive/Pages workflows use the verified run artifacts.

## Decision-aware predictive perception research

See [research protocol](docs/decision-research.md) for prior work, mathematical formulation and evaluation assumptions. The new experiment fits a binary transition model on the original SUMO archive and compares six sensing policies on six previously studied demand realizations with future-outcome decision loss. Hypothetical costs are dimensionless and the binary condition is a traffic proxy, not road deterioration. FHWA LTPP ARPED is a candidate source for later observed pavement validation; no data import or real maintenance savings claimed.

## Capacity-aware decision study and Ontario data audit

The first predictive decision study found no superiority over current VoI; three settings produced identical decisions across policies. The follow-up explicitly caps abstract follow-up flags at 3 or 10 per epoch. It computes the exact one-target expected utility improvement relative to the marginal competing target, sums these as an approximate viewpoint score, and compares with entropy, risk, nearest and prior-only. The 360 runs use previously examined SUMO realizations and are exploratory, not real maintenance interventions. Record realized loss and regret against a hindsight oracle under the same cap. Separately, the Ontario government annual pavement condition CSVs (2022 and 2023) are retrieved and audited for original schema and checksums, under Open Government Licence – Ontario. No temporal matches or physical deterioration predictions until the column semantics and stable segment identity are confirmed. Source: https://data.ontario.ca/dataset/pavement-condition-for-provincial-highways .

## Observed pavement prediction: Ontario

The Ontario source audit succeeded for both 2022 and 2023 releases. The new evaluation strictly matches highway, direction, exact decimal chainage bounds and normalized location labels. Ambiguous duplicate keys and invalid measurements are excluded; no filling missing IDs or fuzzy joins. The observed target is next-year PCI, with persistence, ridge and random forest evaluated using five highway-group folds. Training uses 2023 outcomes from other highways, so this is retrospective spatial holdout, not a fully prospective temporal forecast. Improvements are retained because repair history is unavailable; no untreated deterioration inference. A hypothetical PCI<60, 10%-capacity screening list is evaluated separately, not official treatment policy or field UAV sensing. Ontario Open Government Licence, source: https://data.ontario.ca/dataset/pavement-condition-for-provincial-highways. The audited hashes are pinned; changed source releases fail explicitly.

The observed Ontario study succeeded with 1,824 matched sections across 243 highways; persistence achieved best MAE and low-PCI review recall. The dashboard adds audited PCI and both decision simulations; it recomputes reported errors and means from the source CSVs. A follow-up attempts official 2020/2021 XLS downloads, accepts only a uniquely matched normalized header, records original file hashes and schema, and fits only 2021/2022 outcomes on highways outside each 2023 evaluation fold. It uses 2023 only as evaluation, although the development outcomes were already examined. If historical schemas do not match, the job fails rather than guessing. See Actions for actual outcomes.

Historical workbook audit: the first temporal run retrieved both source XLS files but failed because 2021 uses the literal heading `Pavements_Section_From`. An explicit alias (not fuzzy matching) and pinned original workbook hashes address this. Exact section matching and all original evaluation restrictions remain unchanged.

## Decision-value inspection on observed pavement labels

The new experiment uses actual Ontario PCI<60 labels from matched 2023 road sections, with logistic probability estimates fitted only on 2020→2021 and 2021→2022 transitions from highways outside each evaluation fold. It simulates binary inspection responses (assumed 80% or 95% sensitivity/specificity) with 5% or 10% inspection budgets and a separate 10% follow-up capacity. Decision VoI, entropy, risk, random and prior-only share the same fitted probabilities, sensor model and loss. Five seeds and five highway folds produce 500 runs. Costs 5:1 are hypothetical, not monetary. No simulated geographic flight, actual camera measurement or repair outcome claimed. Raw outcomes are observed; sensing and policy decisions are simulated. Earlier results already examined the 2023 labels; this is exploratory retrospective evaluation.

## Energy and communication constrained cooperative decision study

The new experiment tests 288 runs on six archived SUMO realizations. It uses two UAV planner abstractions, assumed per-UAV energy caps 64/70 kJ, mandatory 2 kJ hover per 20 s epoch, 8 J/m movement and 7 J per observation/transmission. Packet limits 2/6 per UAV per epoch and one-epoch delayed delivery with hypothetical distance-based loss are applied equally across policies. Cooperative VoI reserves selected targets against same-epoch duplication, compared with independent VoI (no reservation), cooperative entropy and prior-only. The reported energy is modeled, not measured, and excludes takeoff, return/landing, battery and flight dynamics. The link model is not a real RF protocol. No actual UAV control, no collision avoidance, no field or scientific novelty claim. Earlier-year Ontario results are recorded in the technical report.

## Historical and observed-label decision evidence audit

The archived dashboard verifies the historical source checksums and exact equality of matched 2022/2023 labels against the earlier observed baseline, recomputes regression errors, checks the complete 500-run observation-policy grid and recomputes decision loss and oracle regret from counts. It reports paired fold means and leave-one-fold-out sensitivity against entropy, without treating repeated seeds or overlapping training folds as independent observations. This is descriptive retrospective evidence, not inference of field savings.

## Adaptive redundancy-aware cooperation

Following the negative decision-loss result for strict reservations, a new policy evaluates the expected marginal value of additional same-epoch observations over all earlier reserved sensor/packet outcomes, including packet non-delivery. It uses no realized same-epoch observation or delivery outcomes in its choices. Fixed competing-target cutoffs and additive viewpoint values are approximations, not exact joint optimization. Compare the adaptive policy with the four original policies under identical resource assumptions using three fresh sensor seeds (7000–7002), six previously examined SUMO realizations and four budget/link configurations: 360 evaluations. No guarantee of improvement or field validation. Original benchmark defaults remain unchanged; use --adaptive for the new protocol. Energy and radio models remain hypothetical.

The archived console now audits both the 288-run resource study and the 360-run adaptive study, checks complete design grids and bounds, recomputes aggregate and paired scenario means, and displays loss, modeled energy, distance and duplication together. Adaptive VoI did not improve decision loss versus independent VoI in any of four settings. Reduced travel is not a claim of overall superiority. Different sensor seed sets are analyzed separately. See the technical report for source runs.

## Empirical multi-objective policy selection

The Pareto analysis uses the audited 360-run adaptive archive, with separate fronts for each resource configuration. It minimizes decision loss, modeled energy, uncovered fraction and attempted packets; the zero-resource prior baseline remains eligible. Three illustrative fixed weight profiles are evaluated through leave-one-scenario-out selection, averaging three sensor seeds per scenario. The held scenario does not participate in selection, but all six scenarios were previously examined. This is retrospective policy selection, not global trajectory optimization or new simulation. Results and provenance appear in the dashboard and the Empirical Pareto policy selection workflow.
