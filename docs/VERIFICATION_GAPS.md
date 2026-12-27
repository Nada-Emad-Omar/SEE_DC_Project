# Verification Gaps, Contradictions & Open Questions

Every claim in `README.md` and `docs/DOCTOR_TECHNICAL_BRIEF.md` was checked against actual source code, trained model artifacts, and saved CSV/JSON outputs. Items that **could not** be fully verified from local code/data — or where reports and hardware telemetry diverge — are documented transparently here.

---

## 1. Missing Measurements & Hardware Observability Gaps

| Gap | Evidence | Impact | Status |
|---|---|---|---|
| **No per-CRAC electrical wattmeters** | `logics_Tot_cdz_kw` is a single hall-level aggregate meter (`plugin=logics_pub/metric=Tot_cdz`). Individual `cdz1..cdz6` power columns do not exist. | Individual CRAC energy savings **cannot** be measured or isolated directly. Regularized per-CRAC regression suffers collinearity (`cdz6 fan@60% = 0.000 kW`, `cdz3 comp@100% = 12.39 kW` vs `cdz1 = 29.80 kW`). | **Open (hardware limitation)** |
| **No verified CRAC floor coordinates** | `cooling_units_meta.{x_m, y_m, z_m}` are explicitly `NULL` in raw Marconi100 metadata and `twin_scene_v2.json`. | Spatial rack-to-CRAC airflow coupling cannot be derived geometrically without guessing. `nearest_crac_*` features were removed in `team_data_v2`. | **Open (metadata limitation)** |
| **Uncalibrated CHW flow units** | `schneider_Portata_1` (`plugin=schneider_pub/metric=PLC_PLC_Q101.Portata_1`) has raw integer values (`~1,432–7,071`) with no confirmed L/s or m³/h conversion factor. | `chw_flow_raw` equations and pump affinity curves operate in normalized `flow / flow_ref` units. | **Needs facility BMS spec** |
| **No real BMS/PLC write-command telemetry** | All Vertiv and Schneider columns are historical read-only sensor telemetry (`Supply_Air_Temperature_Set_Point` is constant: `15 °C` on `cdz1–4`, `18 °C` on `cdz5–6`). | Treating `fan`, `comp`, `fc`, `chw_sup`, and `chw_flow` as writable RL actions is a **digital-twin simulation abstraction**, not validated field actuation. | **Decision-support only** |
| **No RDHx settings in dataset/simulator** | No rear-door heat exchanger telemetry exists in `team_data_v2` or `physics_sim_rl`. | Cannot report RDHx as controlled or optimized. | **Out of scope** |

---

## 2. Training / Evaluation Log Gaps

| Item | Detail | Status |
|---|---|---|
| **Split CRAC+Chiller (16+2) per-generation CSV log** | `crac_chiller_level_benchmark.py` printed validation checkpoints to stdout (`gen 1/26` → `26/26`) and saved `.npz` weights + final test CSVs, **but did not save a per-generation CSV**. Therefore Figure 8 plots the archived 3-seed `sa_rl_training_history.csv` (Hall-level reference) and labels that explicitly. | **NEEDS RE-ARCHIVE** if multi-seed Split learning curves are requested |
| **Split CRAC+Chiller (16+2) multi-seed variance** | Only `seed=44` was trained for `pol_crac_only_16.npz` and `pol_chiller_only_2.npz` (whereas Hall-level `SA-RL` has 3 seeds `42, 43, 44`). | **Needs multi-seed run** for statistical confidence bounds |
| **Per-constraint Safety Shield override breakdown** | `crac_chiller_level_benchmark.py` logs total `shield_interventions` (`1,725` for Split RL), **not** counts broken down by reason (`slew_rate_limit`, `free_cooling_blocked_by_weather`, `pred_rack_max>30.0C`). The live `SEE_DC_Platform` pipeline **does** log full `shield_reasons` per tick in `rl_decisions`. | **Fixed going forward** in `rl_decisions` |
| **Hotspot Model 1 original saved checkpoint** | No pre-trained Model 1 `.joblib`/`.cbm` file existed inside `D:\NTI_Project\Dataset`; we trained a faithful reproducible monotone LightGBM bundle (`model1_hotspot_bundle.joblib`, `+15m` and `+60m`) strictly following `train_eval_model1_v2.py` with user approval. | **Resolved (reproducible artifact created)** |
| **Model 3 original `model3_results/` vs `model3_results_final/`** | Two saved bundles exist in `AnomalyDetection/`. Per `model_manifest.json` and `final_model_report.txt`, `SEE_DC_Platform` exclusively uses `model3_results_final/saved_models/model3_anomaly_detector_final.joblib`. | **Resolved** |

---

## 3. Scientific & Modeling Caveats

1. **Simulated vs. real-world energy savings:** The headline **`+5.68%` (`4,770.8 kWh`)** for Split CRAC + Chiller RL (16+2) is a **Sim-vs-Sim** cooling-plant energy reduction over `280.58 h` (`3,367` unseen test steps), **not** a measured real-world reduction and **not** whole-DC saving (including fixed IT load `218,909.4 kWh`, whole-DC saving is `~1.57%`).
2. **Extended vs. grounded bounds discrepancy in older reports:** Earlier READMEs (`physics_sim_rl/README_v2.md`) and `SA-RL` reported **`+6.01%`** to **`+8.23%`** because `config.py` allowed `fan_min_pct = 45.0%` (raw telemetry never drops below **`60.0%`**) and `fc_max = 1.0` (raw physical hall max with `cdz5–6 ≡ 0` is **`4/6 = 0.667`**). `SEE_DC_Platform` enforces the **strictly grounded bounds (`fan ≥ 60%`, `fc_cdz5..6 ≡ 0`)**.
3. **Model 1 & Model 3 missing features on minimal MQTT ticks:** The live `dc/gateway/tick` payload (20 servers, rack 9 sample) omits several rolling/host features (`ganglia_mem_used_pct`, `ganglia_load_one`, `weather_dew_point_c`, etc.). `HotspotDetector` and `AnomalyDetector` impute missing columns using **train-only medians**; for full production fidelity, gateway ticks should carry all 120 servers and those fields when available.
4. **Model 3 real fault-label sparsity:** All `630` real `fan_fault_flag == 1` rows occur on **server `833` in `22-01` `train`** (`0` in `val`/`test`). Real cooling-plant fault labels do not exist; Task 2 anomaly precision/recall (`0.9673 / 0.9857`) rely on simulated residual fault scenarios.
5. **Model 3 cross-season tree extrapolation:** In `final_model_report.txt`, CatBoost Task 2 shows `OOF R² = 0.9637`, `Frozen Test R² = 0.9772`, but drops to `R² = -0.0780` under unseen-season Walk-Forward splits (expected tree extrapolation behavior when a season is absent from training).
6. **Model 1/3 outputs are NOT fed into Split RL policies:** All 3 models run in parallel on the shared telemetry stream. Split RL policies (`pol_crac_only_16.npz`, `pol_chiller_only_2.npz`) take the 22-dim physics state `build_rich_obs(...)` — they do **not** consume Model 1 or Model 3 outputs directly.
7. **Grafana local runtime absent:** Grafana and Docker are not installed on this Windows host. Complete provisioning YAML and Live/Historical dashboard JSONs are generated and ready to mount into any Grafana instance pointing at the existing Supabase PostgreSQL host.
8. **MQTT payload `scenario_id` absent in raw live ticks:** Exact incoming `dc/gateway/tick` messages omit `scenario_id` and `is_simulated`; `backend/mqtt_subscriber.py` assigns default IDs (`historical_replay_live` or `sim_live_stream`) automatically when missing.
