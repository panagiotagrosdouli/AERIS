# AERIS v1.0 release candidate — technical evaluation

AERIS is independent research software in intelligent transportation and active perception. This report is an evidence register, not a peer-reviewed paper, certified product, or assertion of scientific novelty. All values below are from successful GitHub Actions logs; run links contain source artifacts and reproducibility information.

## Verified experiments

| Experiment | Inputs and protocol | Results | Run |
| --- | --- | --- | --- |
| Traffic forecasting | UCI Metro Interstate Traffic Volume; temporal split, 27,130 training and 6,783 test samples | Ridge MAE 294.85 vehicles/h; persistence 585.53; previous-day 565.47. Ridge RMSE 428.02. | [50012052843](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50012052843) |
| Traffic simulation | OSM Thessaloniki extract; hypothetical demand; SUMO, seed 42, 900 s | 74 inserted, 62 completed trips; mean completed-trip duration 108.16 s, waiting 14.69 s. | [50012052843](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50012052843) |
| UAV translational physics | PyBullet, real OSM geometry, ideal thrust vector | 5/5 waypoints; 180.13 m trajectory; 34.02 s, 20 m height. | [50013245919](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50013245919) |
| V2X geometric proxy | SUMO FCD, 7,810 vehicle-time samples; 69 hypothetical RSUs | At 100 m: V2I 96.15%, V2V 60.20%. Not a radio or packet-delivery result. | [50013819956](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50013819956) |
| Active perception | Three fixed SUMO snapshots; 20 paired seeds, three policies; 180 runs | Coverage: active 44.93%, nearest 44.93%, fixed 15.94%; Brier 0.180, 0.180, 0.226 respectively. Active did not improve on nearest. | [50014948004](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50014948004) |
| Maintenance workload | NYC 311 pothole-related requests; 1,068 training days, 365 test days | Ridge MAE 21.22 requests/day; previous day 32.76; previous week 27.93. | [50014522565](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50014522565) |
| Portable ONNX inference | Same fitted maintenance workload model, x86-64 CPU | 276-byte graph; max absolute parity error 3.12e-5; median 0.005298 ms over 500 calls, excluding feature extraction. | [50014522565](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50014522565) |
| PX4/Gazebo | Isolated x500 SITL receive-only telemetry smoke test | 350 messages: 149 local positions, 125 attitude, 73 global positions, 3 heartbeat. Not flight. | [50015675540](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50015675540) |
| COLMAP sparse SfM | 32 real South Building photographs | 32/32 registered, 16,537 points, 70,557 observations, mean reprojection error 0.452703 px. | [50015917077](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50015917077) |
| Dynamic active perception | 30 SUMO snapshots, 10 seeds per policy, distance-dependent sensing | Brier: active 0.05211, nearest 0.06652, fixed 0.06381. Coverage: active 19.28%, nearest 76.81%, fixed 52.17%. Active trades coverage for estimation error. | [50019264297](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50019264297) |
| V2I packet queue abstraction | 15 runs, three hypothetical bitrates | Delivery 77.14%, 87.16%, 87.16% at 64, 256, 1000 kbps. Mean delivered latency 64, 18.00, 4.61 ms. Not a real radio protocol. | [50019264297](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50019264297) |
| Coverage-aware policy | 100 runs; early/late temporal windows, selected weight 1.0 | Evaluation coverage 45.80% vs active 16.81%, nearest 76.81%; Brier 0.05943 vs 0.05610 and 0.07663 respectively. Misses 50% coverage target. | [50020442020](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50020442020) |
| CrackForest Random Forest | 82 training / 35 evaluation real images | Macro F1 0.25334, micro crack IoU 0.12380; dark threshold 0.19884 and 0.11255. | [50020573764](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50020573764) |
| CrackForest U-Net | 65 train / 17 validation / 35 previously examined evaluation images | Macro F1 0.54805; micro F1 0.55727; crack IoU 0.38626; precision 0.44594; recall 0.74268. | [50021856851](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50021856851) |
| Frozen policy multi-scenario validation | Six new SUMO realizations on same OSM network, 10 sensor seeds, 5 policies, 300 evaluations | Brier: active 0.07051, coverage-aware 0.07495, nearest 0.08114, fixed 0.07938, prior-only 0.08330. Coverage-aware 51.69% vs active 17.58% and nearest 76.81%; travel 1090.43 m vs 756.48 and 1400 m. Descriptive averages, not field validation. | [50022646450](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50022646450) |
| Predictive decision value | 432 exploratory runs, 20/60 s horizons, 5:1/20:1 costs | At 20 s and 5:1 predictive VoI 0.39217 vs current VoI 0.38264, prior 0.41812. Other three configurations all policies tied. No predictive superiority. | [50025281977](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50025281977) |
| Capacity-aware decision value | 360 exploratory simulated runs, capacity 3/10, 20/60 s | At 20 s, cap 3: VoI loss 1.48567 vs entropy 1.48801, prior 1.65301. Cap 10: 1.24021 vs entropy 1.27345, prior 1.31892. At 60 s VoI does not win either cap. No universal superiority. | [50026049703](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50026049703) |
| Ontario pavement source audit | Official annual CSV, 2022 and 2023 | 1,872 and 1,890 non-header rows respectively, source hashes and observed column schema recorded. PCI, DMI, IRI; no rut depth column in these two exports. | [50026049703](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50026049703) |
| Ontario observed PCI | 1,824 exact matched 2022/2023 sections, 243 highways; five group folds | Persistence MAE 3.7705, RMSE 7.4128, screening recall 83.59%; ridge 4.5056, 6.8246, 79.69%; RF 4.2596, 6.9238, 74.22%. Persistence wins MAE and screening. No repair history; retrospective spatial holdout. | [50026647312](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50026647312) |
| Ontario earlier-year temporal and highway holdout | 840 historical transitions; 1,824 evaluation sections; 243 highways | Persistence MAE 3.77046, RMSE 7.41281; ridge delta MAE 4.27402, RMSE 7.01878; RF delta MAE 4.10272, RMSE 6.97014. No MAE improvement; no untreated deterioration inference. | [50029161472](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50029161472) |
| Integrated console | Archived experiment artifacts; Chromium playback test | Successful unified geospatial and exact-epoch replay browser check. | [50021857525](https://github.com/panagiotagrosdouli/AERIS/actions/runs/50021857525) |

## Interpretation and limitations

- The UCI and NYC datasets are historical observations from different cities, not live Thessaloniki sensor data. NYC requests measure reported workload, not unique physical defects or road deterioration.
- SUMO demand and sensor parameters are hypothetical. All simulated states and trajectories are labelled. The road extract was incomplete for some turn restrictions/public transport lines. Mean trip time excludes unfinished vehicles.
- Active perception ties nearest-first in this experiment. Identical priors and homogeneous sensors can make information gain equivalent to first-visit selection. Do not claim superiority without independent, varied conditions. One snapshot had zero positive targets; aggregate F1 is affected by prevalence and the zero-positive convention.
- V2X is a distance-only reachability proxy; radio propagation, latency, throughput and delivery are untested.
- PX4 telemetry is SITL only, with no autonomous flight verified here. PyBullet is a different, simplified physics model.
- YOLO/RDD2022 remains blocked by upstream HTTP 403 responses. COLMAP succeeded on a building benchmark; reprojection error measures image-space consistency, not absolute scale or road-surface accuracy. Real devices, georegistered 3D city reconstruction, production security, and field validation remain open.
- CrackForest is non-commercial research only; both models reuse the same development evaluation images, with different training sizes. No independent final test, pothole detection or field georegistration. See source https://github.com/cuilimeng/CrackForest-dataset.
- No claims of independent scientific novelty; see related work in architecture.md.

## Data attribution and reproduction

- Hogue, J. (2019). Metro Interstate Traffic Volume [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5X60B. CC BY 4.0: https://creativecommons.org/licenses/by/4.0/. AERIS selects a chronological subset, constructs lag features, and generates predictions.
- © OpenStreetMap contributors, ODbL 1.0. https://www.openstreetmap.org/copyright. Original extract, derived SUMO network and manifests are available in the linked simulation artifact.
- NYC Open Data, 311 Service Requests: https://data.cityofnewyork.us/d/erm2-nwe9. AERIS aggregates pothole-related reports by date; no addresses or individual records are published here.
- Eclipse SUMO: https://eclipse.dev/sumo/. PyBullet: https://pybullet.org/. PX4: https://docs.px4.io/. COLMAP: https://colmap.github.io/. RDD2022: https://doi.org/10.6084/m9.figshare.21431547.v1.
- Related European research: iDriving, Horizon Europe grant 101147004, https://cordis.europa.eu/project/id/101147004. Independent implementation, no affiliation.

## Release criteria
The release candidate is for reproducible offline research and demonstrations. Before a field-ready release: verify vision and road-specific metric photogrammetry, test actual flight in isolated SITL, evaluate independent ground truth and calibrated sensors, add authenticated production deployment and device access controls, complete licensing/privacy review.
