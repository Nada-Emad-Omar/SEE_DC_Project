# SEE DC — Integrated Digital Twin Platform

An end-to-end **simulation and decision-support Digital Twin** for the Marconi100 data center environment (`120` servers across `6` monitored racks, `6` Vertiv CRAC units `cdz1–cdz6`, and `1` Schneider chilled-water plant loop), unifying:

1. **Hotspot Detection (Model 1)** — Monotone LightGBM `+15 min` / `+60 min` server inlet temperature & hotspot forecaster.
2. **Anomaly Detection (Model 3)** — Dual-task server telemetry (`Ensemble_PCA_Context`) and cooling-plant residual (`CatBoost_Residual`) anomaly detector.
3. **Split CRAC + Chiller RL Optimization (16+2 Actions)** — Modular reinforcement learning controller combining a 16-action per-CRAC policy and a 2-action shared chilled-water policy, wrapped by an independent hard-constraint Safety Shield and calibrated 5-Phase Physics Simulator.

> **Important Scope Notice (Simulation & Decision-Support Only):**  
> This platform **never issues real BMS/PLC write commands**. All RL control actions and energy-saving figures (`+5.68%` on the 280.58 h unseen test benchmark; `+3.87%` on the 7-day simulated demo scenario) are **simulated cooling-plant estimates**, *not* measured real-world electrical savings and *not* whole-data-center savings. Individual CRAC electrical power meters do **not** exist in the Marconi100 telemetry.

---

## Part A — Project Overview & System Architecture

### The Problem
High-density GPU data centers waste substantial cooling energy through conservative, static operating setpoints (e.g., locked `16.0 °C` chilled-water supply, fixed CRAC supply setpoints, and reactive fan/compressor staging) while risking localized thermal hotspots and undetected hardware/cooling-plant faults.

### Architecture Overview

```mermaid
flowchart LR
    subgraph IN["Data Sources"]
        SG["Scenario Generator\n(2,016 x 5-min ticks,\nSIMULATED)"]
        GW["Live Gateway Replay\n(exact dc/gateway/tick JSON)"]
    end

    subgraph BUS["Existing MQTT Broker"]
        MQ["HiveMQ WSS (:8884)\nor Local Mosquitto (:1883)\nTopic: dc/gateway/tick"]
    end

    subgraph BE["Backend & Existing DB"]
        SUB["backend/mqtt_subscriber.py\n(atomic ON CONFLICT writes)"]
        DB[("Existing Supabase\nPostgreSQL")]
        API["FastAPI Read-Only API\n(backend/api/main.py)"]
    end

    subgraph AI["AI Processing Pipeline (Parallel, Shared Stream)"]
        ORCH["pipeline/orchestrator.py\n& processing_service.py"]
        M1["Model 1: Hotspot Detection\n(LightGBM Huber, 61 feats)\n+15m & +60m forecasts"]
        M3["Model 3: Anomaly Detection\nTask 1: Ensemble_PCA_Context\nTask 2: CatBoost_Residual"]
        RL["Split CRAC + Chiller RL\n(16 CRAC + 2 CHW actions)\n+ Safety Shield + Physics Sim v2"]
    end

    subgraph VIS["Visualization & Reporting"]
        GF["Grafana Dashboards\n(Live & Historical Views)"]
        SUM["scenario_summaries\n+ JSON summary reports"]
    end

    SG -->|"mqtt/publisher.py"| MQ
    GW -->|"dc/gateway/tick"| MQ
    MQ --> SUB --> DB
    DB --> ORCH
    ORCH --> M1 --> DB
    ORCH --> M3 --> DB
    ORCH --> RL --> DB
    DB --> SUM
    DB --> API
    DB --> GF
```

### How the Three AI Models Work Together
All three models run **independently in parallel** over the same chronological telemetry stream stored in Supabase (`scenario_id`, `ts`). They are orchestrated and checkpointed per `(scenario_id, ts, model_name)` in `processing_state` so no tick is processed twice.

- **Model 1** predicts *future* server inlet temperatures (`+15 min`, `+60 min`) and flags ASHRAE hotspot risks (`≥ 27.0 °C` WARN, `≥ 30.0 °C` CRIT).
- **Model 3** flags *current* abnormal server telemetry (Task 1) and abnormal cooling-plant power consumption relative to expected IT/weather/control load (Task 2).
- **Split RL (16+2)** proposes *energy-saving cooling actions* (`16` CRAC + `2` CHW), filters them through an independent Safety Shield, simulates both baseline and optimized trajectories identically, and records requested vs. executed actions plus simulated energy savings.
- **Note:** Model 1 and Model 3 outputs are **not** currently fed as inputs to the Split RL policies (confirmed in `models/split_rl_optimization/controller.py` and noted in [`docs/VERIFICATION_GAPS.md`](docs/VERIFICATION_GAPS.md)).

### Folder Structure
```text
SEE_DC_Platform/
├── backend/
│   ├── api/main.py                      # Read-only FastAPI (/health, /db/counts, /scenarios, /live/latest)
│   ├── mqtt_subscriber.py               # Reuses iot_db schema; atomic upserts; supports raw ticks w/o scenario_id
│   └── supabase_client.py               # Supabase connection, migration runner, idempotent helpers
├── config/
│   └── settings.py                      # .env loader (falls back to iot_db/.env), hivemq/local MQTT profiles
├── database/
│   └── migrations/001_extend_for_platform.sql  # Purely additive migration (already applied to live Supabase)
├── docs/
│   ├── DOCTOR_TECHNICAL_BRIEF.md        # Presentation-ready brief for Dr. Roaa
│   ├── VERIFICATION_GAPS.md             # Open hardware gaps, unarchived logs & caveats
│   └── figures/rl_architecture/         # 8 reproducible PNG+SVG figures + FIGURE_INDEX.md
├── evaluation/
│   ├── generate_rl_architecture_figures.py
│   └── outputs/sim_1w_demo_001_summary.json    # Verified 7-day offline run summary (gitignored)
├── grafana/
│   ├── provisioning/                    # PostgreSQL datasource & dashboard YAML provisioning
│   └── dashboards/                      # Live Monitoring & Historical Scenarios JSON dashboards
├── models/
│   ├── hotspot_detection/               # train_hotspot_model.py, predictor.py, artifacts/
│   ├── anomaly_detection/               # detector.py (read-only wrapper around Model 3 final joblib)
│   └── split_rl_optimization/           # controller.py (importlib-safe physics wrapper), energy_accounting.py
├── mqtt/
│   ├── configuration/mosquitto_local.conf
│   └── publisher.py                     # Publishes .json/.jsonl ticks with --broker hivemq|local
├── pipeline/
│   ├── inference_scheduler.py
│   ├── orchestrator.py                  # CLI entry for offline JSONL or Supabase pipeline
│   └── processing_service.py            # Chronological 3-model runner & summary aggregator
├── scenario_generator/
│   ├── generator.py                     # 7-day Marconi100-faithful simulated scenario generator
│   └── scenarios/sim_1w_demo_001.{jsonl,meta.json}
├── tests/
│   └── test_platform_core.py            # 3 unit tests (constraints, energy formula, raw tick schema)
├── .env.example
├── .gitignore
├── pyproject.toml                       # UV project & dependency definition
└── uv.lock                              # Locked reproducible environment
```

---

## Part B — Hotspot Detection Model (Model 1)

* **Source files:**
  * Original training design (read-only): `team_data_v2/01_for_Nada_Model1_Temp_and_MPC/train_eval_model1_v2.py`
  * Schema: `team_data_v2/01_for_Nada_Model1_Temp_and_MPC/model1_schema.json`
  * Platform trainer & artifact: [`models/hotspot_detection/train_hotspot_model.py`](models/hotspot_detection/train_hotspot_model.py) → `models/hotspot_detection/artifacts/model1_hotspot_bundle.joblib` (`0.23 MB`, `model_version = model1_lgbm_mono_perunit_v1`)
  * Inference wrapper: [`models/hotspot_detection/predictor.py`](models/hotspot_detection/predictor.py) (`HotspotDetector`)
* **Task type:** Multi-horizon **delta-temperature regression** (`target_delta_15m`, `target_delta_60m`), converted to absolute future intake temperature via `pred_temp_c = ipmi_ambient + pred_delta_c`, then thresholded into hotspot status.
* **Algorithm & hyperparameters:** `lightgbm.LGBMRegressor` with `objective="huber"`, `alpha=0.6`, `n_estimators=1200` (early stopping `50` on validation MAE; converged at `best_iter=45` for `+15m`, `48` for `+60m`), `learning_rate=0.05`, `num_leaves=63`, `min_child_samples=120`, `subsample=0.8`, `colsample_bytree=0.8`, `reg_alpha=1.0`, `reg_lambda=5.0`, `random_state=42`, and physics-grounded **`monotone_constraints`** (`recommended_monotone_per_unit`).
* **Inputs:** `61` per-unit features (`feature_cols_per_unit_crac`), combining server IPMI/Ganglia telemetry, derived power-to-airflow features, all `6` CRAC unit readings (`cdz1–cdz6`), chilled-water telemetry, and outdoor weather.
* **Preprocessing:**
  * Missing values imputed with **train-only medians** (`train_medians`).
  * Train-only winsorization (`[0.1%, 99.9%]`) on `ganglia_load_one`, `derived_power_per_fan_rpm`, `ipmi_p_power_w`, `ganglia_gpu_power_sum_w`, and `ipmi_ps_input_power_w`.
* **Dataset & split:** `model1_server_temp_5m.parquet`, chronological `train` / `val` / `test` splits (`val`: `424,920` rows at `+15m`, `419,520` at `+60m`; `test`: `404,465` rows at `+15m`, `396,860` at `+60m`).
* **Hotspot rule & outputs:** Rule-based ASHRAE thresholds (no fabricated confidence scores):
  * `NORMAL`: `pred_temp_c < 27.0 °C`
  * `WARN`: `27.0 °C ≤ pred_temp_c < 30.0 °C`
  * `CRIT`: `pred_temp_c ≥ 30.0 °C`
  * Stored columns in `hotspot_predictions`: `scenario_id`, `ts`, `rack_id`, `server_id`, `horizon_min`, `current_temp_c`, `pred_temp_c`, `pred_delta_c`, `is_hotspot`, `severity`, `model_version`.

### Verified Results (`models/hotspot_detection/artifacts/metrics_summary.json`)

| Horizon | Split | Rows | Best Iter | MAE (°C) | RMSE (°C) | R² (Temp) | R² (Delta) | Hotspot F1 | RackMax MAE (°C) | Rack Hotspot F1 |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **+15 min** | `val` | 424,920 | 45 | 0.2465 | 0.5258 | 0.9754 | 0.0623 | 0.9398 | 0.1494 | 0.9794 |
| **+15 min** | `test` | 404,465 | 45 | **0.2785** | 0.5824 | **0.9649** | 0.0523 | **0.9335** | **0.1460** | **0.9789** |
| **+60 min** | `val` | 419,520 | 48 | 0.3869 | 0.7476 | 0.9500 | 0.0680 | 0.9055 | 0.2501 | 0.9655 |
| **+60 min** | `test` | 396,860 | 48 | **0.4384** | 0.8966 | **0.9169** | 0.0582 | **0.8991** | **0.2468** | **0.9688** |

* **Practical example:** For `rack_9/server_180` at `ipmi_ambient = 17.067 °C`, `ipmi_ps_input_power_w = 780.0 W`, `ganglia_gpu_power_sum_w = 161.12 W`, `cdz1–6` readings, and `weather_temp_c = 21.52 °C`, `HotspotDetector.predict_frame()` computes `pred_delta_c` for both `+15m` and `+60m`, adds `17.067 °C`, and classifies the server as `NORMAL` (`< 27 °C`).
* **Limitations:** No calibrated probability/confidence is emitted by LightGBM point regression. Low `R² (Delta)` (`0.05–0.07`) reflects small 15–60 min residual swings around persistent intake temperatures. Minimal live MQTT payloads omitting `ganglia_mem_used_pct` or `ganglia_load_one` rely on train-only median imputation.

---

## Part C — Anomaly Detection Model (Model 3, Dual-Task)

* **Source files (read-only reuse):**
  * Bundle: `team_data_v2/02_for_Youmna_Model2_Cooling_and_Model3_Anomaly/AnomalyDetection/model3_results_final/saved_models/model3_anomaly_detector_final.joblib`
  * Manifest & Report: `model3_results_final/model_manifest.json`, `model3_results_final/final_model_report.txt`
  * Inference wrapper: [`models/anomaly_detection/detector.py`](models/anomaly_detection/detector.py) (`AnomalyDetector`, `MODEL_VERSION = "model3_final_dual_task"`)
* **Reload & leakage audit (`final_model_report.txt`):** `ALL_PASSED=True`; `max_diff_t1 = 0.000000`, `max_diff_t2 = 0.000000`.

### Task 1 — Server Telemetry Anomaly (`server_telemetry_anomaly`)
* **Algorithm:** `Ensemble_PCA_Context` (unsupervised/semi-supervised anomaly scoring calibrated on healthy baseline).
* **Exact 15 features (`model_manifest.json`):** `ipmi_ambient`, `ipmi_ps_input_power_w`, `ipmi_p_power_w`, `ipmi_p_mem_power_w`, `ipmi_fan_rpm_avg`, `ipmi_fan_rpm_min`, `ganglia_cpu_util_pct`, `ganglia_mem_used_pct`, `ganglia_load_one`, `ganglia_gpu_power_sum_w`, `ganglia_gpu_temp_max_c`, `derived_power_per_fan_rpm`, `vertiv_avg_Supply_Air_Temperature`, `vertiv_avg_Fan_Speed`, `weather_temp_c`.
* **Thresholds:** `warn_fpr1pct = 3.6052`, `crit_fpr0p2pct = 4.8974`.
* **Verified results (`final_model_report.txt`):**
  * Frozen Test (synthetic benchmark): Accuracy `0.9984`, Precision `0.9917`, Recall `0.8950`, **F1 `0.9409`**, **PR-AUC `0.9914`**, ROC-AUC `0.9999`, healthy FPR **`0.0056`** (`0.00520 ms/row`).
  * Real Server-833 fan-fault CV holdout (`630` positives): Recall **`1.0000`**, Precision `0.8537`, F1 `0.9211`, Event Recall `1.0000`, Mean Delay `0.00 min`. (Ablation without `ipmi_fan_rpm_min`: Recall `0.5048`, F1 `0.5922`.)
  * Practical example (verified in smoke test on `iot_db/sample_gateway_tick.json`): flagged `rack_9/server_184` (`CRITICAL`, `ipmi_ambient = 14.6` vs expected `19.156 °C`) and `rack_9/server_192` (`CRITICAL`, `ipmi_p_mem_power_w = 74.0` vs expected `69.527 W`).

### Task 2 — Cooling-Plant Residual Anomaly (`cooling_plant_residual_anomaly`)
* **Algorithm:** `CatBoost_Residual` (predicts expected cooling-plant power; alerts on percentage residual deviation).
* **Exact 21 features (`model_manifest.json`):** `weather_temp_c`, `weather_humidity_pct`, `logics_Tot_ict_kw`, `vertiv_avg_Fan_Speed`, `vertiv_avg_Compressor_Utilization`, `vertiv_avg_Free_Cooling_Status`, `schneider_Temp_mandata_c`, `schneider_Portata_1`, `outdoor_minus_chw_c`, `it_kw_per_flow`, `fan_x_comp`, `tod_sin`, `tod_cos`, plus 5-min diff (`_diff5m`) and 30-min rolling mean (`_rmean30m`, requires `≥ 6` chronological ticks) for `weather_temp_c`, `logics_Tot_ict_kw`, `vertiv_avg_Compressor_Utilization`, and `schneider_Portata_1`.
* **Thresholds:** `warn_pct = 4.9082%`, `crit_pct = 5.6444%`.
* **Verified results (`final_model_report.txt`):**
  * Train OOF: R² `0.9637`, MAE `15.632 kW`, F1 `0.8228`, FPR `0.0075`.
  * Validation: R² `0.9820`, MAE `11.864 kW`, F1 `0.9868`, FPR `0.0017`.
  * Frozen Test (simulated residual faults): **R² `0.9772`**, **MAE `13.826 kW`**, **F1 `0.9764`**, **PR-AUC `0.9968`**, healthy FPR **`0.0041`** (`0.05809 ms/row`).
  * **Important caveat:** Under unseen-season Walk-Forward CV, CatBoost drops to `R² = -0.0780`, `FPR = 0.2928` (expected tree extrapolation degradation when a full season is omitted from training).

* **Stored outputs (`anomaly_predictions`):** `scenario_id`, `ts`, `task_name`, `affected_entity`, `rack_id`, `server_id`, `anomaly_score`, `threshold_warn`, `threshold_crit`, `is_anomaly`, `severity` (`NORMAL` / `WARNING` / `CRITICAL`), `explanation`, `top_features` (JSONB), `model_version`.
* **Known limitations:** Real cooling-plant fault labels do not exist (Task 2 fault metrics are from simulated residual modes); all `630` real `fan_fault_flag == 1` rows occur on server `833` in `train`; Task 1 synthetic `GPU_Overheat` recall is `0.4750`.

---

## Part D — Split CRAC + Chiller RL Optimization (16+2 Actions)

* **Source files (read-only reuse):**
  * Policy weights: `physics_sim_rl/results_v2/crac_chiller_level/pol_crac_only_16.npz` (16 CRAC actions) & `pol_chiller_only_2.npz` (2 shared CHW actions)
  * Calibrated physics simulator: `physics_sim_rl/results_v2/physics_params_v2.json` (`simulator.py`, `phase1..4_*.py`)
  * Safety Shield: `physics_sim_rl/safety_shield.py` (`SafetyShield`)
  * Benchmark trainer: `physics_sim_rl/crac_chiller_level_benchmark.py`
  * Platform adapter: [`models/split_rl_optimization/controller.py`](models/split_rl_optimization/controller.py) (`SplitCRACChillerRL`, `POLICY_VERSION = "split_crac_chiller_16_2_grounded_v1"`)
  * Energy accounting: [`models/split_rl_optimization/energy_accounting.py`](models/split_rl_optimization/energy_accounting.py) (`EnergyAccumulator`)

### Why Split CRAC + Chiller RL (16+2)?
Two **decoupled neural policies** (`PolicyMLP`, `in_dim=22`, `hid_dim=18` for CRAC / `16` for Chiller, `tanh` output in `[-1, 1]` rescaled to physical bounds) trained via **elitist Diagonal-CMA** (`n_gens=26`, `pop_size=14`, `elite_k=4`, `seed=44` in `crac_chiller_level_benchmark.py`) inside the shielded closed-loop simulator:
- **Avoids monolithic 18-action search degradation:** Split (`+5.68%`) beats Joint 18-action (`+4.72%`) by `+0.96 pp` and CRAC-only (`+4.56%`) by `+1.12 pp`.
- **Preserves modular equipment ownership:** Air-side CRAC units (`cdz1–cdz6`) and water-side chiller/CHW loop can be tuned, replaced, or audited independently.
- **Honest comparison:** Hall-level grounded RL (5 actions) achieved **`+5.93%`** (`+0.25 pp` higher than Split's `+5.68%`). Split (16+2) is our **selected development architecture** for granularity and modularity — not yet a universally proven winner over Hall-level.

### Exact 22-Dimensional Observation Vector (`build_rich_obs`, `controllers.py`)
1. `obs[0:6]`: Per-rack mean intake temp `(T_avg - 24.0) / 4.0` (racks `[9, 10, 25, 26, 41, 42]`).
2. `obs[6]`: Worst top-of-rack hotspot `(max(T_max) - 28.5) / 2.5`.
3. `obs[7]`: Worst GPU die temp `(max(T_gpu) - 55.0) / 15.0`.
4. `obs[8]`: Thermal headroom `(30.0 - max(T_max)) / 3.0`.
5. `obs[9:12]`: `T_sup`, `T_ret`, `T_chw_ret` (centered/scaled).
6. `obs[12:19]`: Disturbances — `P_IT_hall`, `sum(P_rack)`, `T_out`, `RH`, `tod_sin`, `tod_cos`, `fc_margin = clip(18.0 - T_out, -10, 15) / 10`.
7. `obs[19]`: `crac_capacity_factor` (fault awareness).
8. `obs[20:22]`: Previous `fan_pct` and `chw_sup_c` (slew-rate awareness).

### Exact 18 Actions & Hardware-Grounded Bounds (`PU_LO`, `PU_HI`, `GROUNDED_LIMITS`)

| Agent | Action Slice | Controlled Variable | Hardware Range | Max Slew / 5-min Step | Constraint Notes |
|---|---|---|---|---:|---|
| **CRAC Agent** (16) | `[0..5]` | `fan_speed_pct` (`cdz1–cdz6`) | **`[60.0, 100.0] %`** | `±6.0 %` | Marconi100 never drops `< 60%` |
| **CRAC Agent** (16) | `[6..11]` | `compressor_pct` (`cdz1–cdz6`) | `[0.0, 100.0] %` | `±10.0 %` | DX trim |
| **CRAC Agent** (16) | `[12..15]` | `free_cooling_status` (`cdz1–cdz4`) | `[0.0, 1.0]` | `±0.25` | **`cdz5 & cdz6` hard-coded `≡ 0.0`** (hall max `4/6 = 0.667`) |
| **Chiller Agent** (2) | `[16]` | `chw_supply_temp_c` (shared) | `[15.0, 22.0] °C` | `±0.50 °C` | Carnot-lift lever |
| **Chiller Agent** (2) | `[17]` | `chw_flow_raw` (shared) | `[2000.0, 7000.0]` | `±400.0` | Uncalibrated raw Schneider unit |

### Physics Simulator Equations (`physics_sim_rl/phase1..4_*.py`, `physics_params_v2.json`)
- **Phase 1 (`phase1_rack_thermal.py`):** Coupled 6-rack RC ODEs for mean intake `T_avg` and independent hotspot `T_max` (10 × 30 s semi-implicit Euler substeps per 5-min control step), plus lagged GPU die model `T_gpu_max`.
- **Phase 2 (`phase2_airflow_heat.py`):** Two-stage identifiable supply/return air loop. Stage A calibrates on `fan == 60.0%` (`75.7%` of train data) to avoid fan/comp co-ramping loopholes; Stage B bounds `c_fan_sup ≤ 2.0 °C` per 100% fan.
- **Phase 3 (`phase3_fan_compressor.py`):** Cubic fan affinity law + DX compressor power (`logics_Tot_cdz_kw` sub-meter):
  * `P_fan = 13.93 * cap * (fan / 60.0)^3` kW
  * `P_comp = cap * (139.35 * c + 5.55 * c^2 + 1.41 * c * max(0, T_ret - T_sup - 4.0))` kW (`P_cdz_base = 1.50 kW`)
- **Phase 4 (`phase4_chiller_loop.py`):** CHW return loop, primary+VFD pump power (`P_pump_base = 22.10 kW`, `P_pump_var = 0.91 kW`, `k_q_pump = 8.78`), and Carnot-lift chiller COP (`P_chiller_aux = 72.54 kW`, `c0_inv_cop = 0.040`, `c_lift = 0.01231/°C`, `c_fc_save = 0.00589`, `c_flow_save = 0.01599`, `P_other = 3.64 kW`):
  * `inv_COP = c0 + c_lift * lift_pos + c_quad * lift_pos^2 - c_fc * fc_eff * fc_drive - c_flow * ln(flow_rel)`
  * `lift_pos = max(0, (T_out - T_chw_sup) + 15.0)`

### Training Objective (`_eval_mode_segments`, `crac_chiller_level_benchmark.py`)
Lower is better (minimized by Diagonal-CMA on **post-shield executed actions**):
`obj = ACLF + 0.20 * (shield_interventions / steps) + 8.0 * mean_norm_slew + 15.0 * thermal_violations`  
where `ACLF = 100 * sum(P_cool_total_kw) / sum(P_it_hall_kw)`.

### Independent Safety Shield (`safety_shield.py`)
Runs outside both policies every 5-minute step:
1. NaN/Inf fallback + hard bound clamp (`fan ≥ 60%`, `fc_max = 4/6`).
2. Weather gate: forces `fc = 0` whenever `T_out > 18.0 °C` or `T_out > T_chw_sup - 1.0 °C`.
3. Slew-rate clamp per 5-min step.
4. 3-step forward physics lookahead (`temp_margin_c = 0.25 °C`): blocks actions predicting `T_max > 30.0 °C`, `T_avg > 27.5 °C`, `T_gpu > 85.0 °C`, or `T_sup ∉ [15.0, 27.0] °C`.
5. Recovery mode escalates cooling if already near/above limits.
* Both **requested** (`requested_actions_18`) and **executed** (`executed_actions_18`) actions plus `shield_reasons` are stored separately in `rl_decisions`.

### Closed-Loop RL Cycle (Worked Example from `sim_1w_demo_001`)
1. **Current telemetry arrives:** `T_out`, `RH`, `P_IT`, per-rack `P_rack`, `T_avg`, `T_max`, `T_gpu`, `T_sup`, `T_ret`, `T_chw_ret`.
2. **`build_rich_obs(...)`** forms the 22-dim normalized state vector.
3. **CRAC Agent** outputs 16 raw actions (`fan`, `comp` for `cdz1–6`; `fc` for `cdz1–4`); **Chiller Agent** outputs 2 shared actions (`chw_sup_c`, `chw_flow_raw`).
4. **Safety Shield** checks bounds, weather gate (`fc=0` when warm), slew limits, and 3-step thermal lookahead; records `intervened` & `reasons`.
5. **Physics Simulator v2** advances **both** the Historical baseline state and Split RL state identically by one 5-min step (`dt = 5/60 h`).
6. **`EnergyAccumulator`** integrates `Power (kW) × (5/60 h)` and logs `rl_decisions`.

### Visual Analytics & RL Architecture Justification

All 8 figures (PNG + SVG) are reproducibly generated by `evaluation/generate_rl_architecture_figures.py` from `physics_sim_rl/results_v2/crac_chiller_level/table_crac_chiller_comparison.csv` (see [`docs/figures/rl_architecture/FIGURE_INDEX.md`](docs/figures/rl_architecture/FIGURE_INDEX.md)).

![RL Architecture Comparison](docs/figures/rl_architecture/01_architecture_comparison.png)
![Simulated Cooling-Plant Energy Saving](docs/figures/rl_architecture/02_energy_saving_comparison.png)
![Cooling Energy Component Breakdown](docs/figures/rl_architecture/03_energy_component_breakdown.png)
![Thermal Safety Comparison](docs/figures/rl_architecture/04_thermal_safety_comparison.png)
![Control Complexity vs Performance](docs/figures/rl_architecture/05_complexity_vs_performance.png)
![Safety Shield Analysis](docs/figures/rl_architecture/06_safety_shield_analysis.png)
![Architecture Decision Matrix](docs/figures/rl_architecture/07_decision_matrix.png)
![Reference Multi-Seed Convergence](docs/figures/rl_architecture/08_training_convergence_multiseed.png)

> *Note on Fig 8:* Shows the archived 3-seed Hall-level `SA-RL` training curve (`sa_rl_training_history.csv`). Per-generation CSV logs were not archived for Split (16+2); documented transparently in [`docs/VERIFICATION_GAPS.md`](docs/VERIFICATION_GAPS.md).

---

## Part E — Comparison of the Three Models

| Model | Input | Main Task | Output | Purpose |
|---|---|---|---|---|
| **Hotspot Detection (Model 1)** | `61` per-unit server + CRAC + CHW + weather features | Multi-horizon delta-temp regression (`+15m`, `+60m`) | `pred_temp_c`, `pred_delta_c`, `is_hotspot`, rule-based `severity` | Identify hot racks/servers ahead of time |
| **Anomaly Detection (Model 3)** | Task 1: `15` server feats; Task 2: `21` plant feats (`30m` history) | Unsupervised/residual abnormal behavior detection | `anomaly_score`, `is_anomaly`, `severity`, `explanation`, `top_features` | Detect server faults & abnormal cooling draw |
| **Split RL (16+2)** | `22`-dim physics state vector (thermal, load, weather, prev ctrl) | Closed-loop cooling optimization (simulation) | `16` CRAC + `2` CHW actions (req vs exec), shield flags, sim kWh estimates | Reduce cooling-plant energy safely |

---

## Part F — Evaluation & Scientific Validity

### Latest Grounded Benchmark (`280.58 h`, `3,367` Unseen Test Steps)
Source: `physics_sim_rl/results_v2/crac_chiller_level/table_crac_chiller_comparison.csv`

| Controller | Bounds | Actions | Cooling Energy (kWh) | Saved (kWh) | Saving (%) | ACU / Fan / Comp (kWh) | Chiller / Pump (kWh) | Peak `T_max` (°C) | Therm Viols | Total Viols | Shield Overrides |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Historical (Operator) | Grounded | 0 | 84,039.0 | 0.0 | 0.00% | 11,002.6 / 4,991.8 / 5,589.9 | 65,729.1 / 6,285.9 | 30.15 | 55 | 1,248 | 0 |
| PID (Industrial) | Grounded | 5 | 83,936.4 | 102.6 | 0.12% | 10,085.7 / 4,286.0 / 5,378.9 | 66,508.4 / 6,321.0 | 29.63 | 0 | 1 | 79 |
| Chiller-Only (vs Hist CRACs) | Grounded | 2 | 82,017.0 | 2,022.0 | 2.41% | 11,704.9 / 5,141.5 / 6,142.5 | 62,509.6 / 6,781.2 | 29.75 | 0 | 6 | 952 |
| Chiller-Only (vs PID CRACs) | Grounded | 2 | 86,892.3 | -2,853.3 | -3.40% | 17,496.6 / 5,178.3 / 11,897.4 | 61,588.8 / 6,785.6 | 29.63 | 0 | 0 | 99 |
| CRAC-Only Per-Unit RL | Grounded | 16 | 80,204.2 | 3,834.8 | 4.56% | 6,693.7 / 4,863.0 / 1,409.9 | 66,141.7 / 6,347.4 | 29.75 | 0 | 1 | 1,754 |
| **Split CRAC + Chiller RL (★)** | **Grounded** | **16+2** | **79,268.2** | **4,770.8** | **5.68%** | **8,274.7 / 5,208.8 / 2,645.0** | **63,191.3 / 6,780.9** | **29.75** | **0** | **7** | **1,725** |
| Joint Per-CRAC + Chiller RL | Grounded | 18 | 80,069.9 | 3,969.1 | 4.72% | 9,123.6 / 5,446.7 / 3,256.0 | 63,336.3 / 6,588.6 | 29.75 | 0 | 5 | 1,719 |
| Hall-Level RL (Grounded) | Grounded | 5 | 79,052.8 | 4,986.2 | 5.93% | 7,692.6 / 5,034.8 / 2,236.9 | 63,690.2 / 6,648.8 | 29.74 | 0 | 4 | 1,759 |
| *Prev SA-RL (Extended bounds)* | *fan≥45, fc≤1* | *5* | *77,122.1* | *6,916.9* | *8.23%* | *5,084.6 / 3,251.5 / 1,412.3* | *64,224.6 / 6,791.6* | *29.75* | *0* | *1* | *1,786* |

### End-to-End 7-Day Platform Demo Verification (`sim_1w_demo_001`)
Generated with `scenario_generator/generator.py` (`2,016` ticks × `5 min` = `168.0 h`, `120` servers, `6` CRACs, `fan ≥ 60%`, `fc_cdz5..6 ≡ 0`, 3 injected faults) and executed offline across all three models (`evaluation/outputs/sim_1w_demo_001_summary.json`):
- **Hotspot Detection:** `483,840` rows (`2,016 × 120 × 2`), `46,342` hotspot rows across racks `[9, 10, 25, 26, 41, 42]`.
- **Anomaly Task 1:** `241,920` rows, `40` anomalies flagged — caught injected Day 5 fault **`rack_41/server_833`**, plus `rack_25/server_519` and `rack_42/server_859`.
- **Anomaly Task 2:** `2,016` rows, `19` cooling-plant anomalies flagged (Day 6 `+18%` surge).
- **Split RL (16+2):** `2,016` decisions, `0` thermal violations (`25` total violations — weather-gate FC slew), `1,406` shield overrides, `fc_mean = 0.0` strictly enforced on `cdz5` & `cdz6`.
  * **Simulated Cooling-Plant Energy:** Baseline `54,726.80 kWh` vs Split RL `52,610.74 kWh` → **`2,116.06 kWh` saved (`+3.87%`)**.
  * **Fixed IT Server Energy:** `132,174.72 kWh` (Whole-DC saving = **`+1.13%`**, never mixed with cooling-plant `%`).
  * **Measured/input aggregate cooling ref:** `55,010.49 kWh`.
  * **Estimated components (Split RL):** Chiller `42,846.86`, Pump `4,072.64`, Fan `3,183.94`, Comp `1,643.77`, Other `611.52`, CRAC Base `252.00` kWh.

### Quantity Classification Matrix
| Quantity | Type | Source |
|---|---|---|
| `logics_Tot_kw`, `logics_Tot_ict_kw`, `logics_cooling_power_kw` | **Measured** (hall aggregate) | Marconi100 / Supabase `facility_telemetry` |
| `cdz1..6` supply/return/fan/comp/fc & `schneider_*` | **Measured** (read-only telemetry) | `cooling_unit_telemetry`, `chiller_plant_telemetry` |
| Individual `cdz1..6` electrical power (kW/kWh) | **Not measured** (missing meters) | N/A — only aggregate `logics_Tot_cdz_kw` exists |
| Cooling-plant savings (`+5.68%` / `+3.87%`) | **Simulated** (Sim-vs-Sim) | Physics Simulator v2 + Safety Shield |
| Per-component energy breakdown (fan/comp/chiller/pump) | **Estimated** (model-decomposed) | Phases 3 & 4 calibrated equations |
| `schneider_Portata_1` physical units (L/s or m³/h) | **Assumed / normalized** | Raw integer units (`flow / flow_ref`) |

---

## Part G — Installation & Execution (Windows PowerShell + UV)

### 0. One-Click Windows Launcher (`SEE_DC_Platform.exe`)
Double-click **`SEE_DC_Platform.exe`** (or run `.\SEE_DC_Platform.exe` in PowerShell) to get an interactive menu that:
- **Prompts you to choose the MQTT broker** (`[1] HiveMQ WSS` vs `[2] Local Mosquitto`, auto-starting local `mosquitto.exe` if selected).
- Can launch the **Full Live Stack** (Subscriber + FastAPI + Portable Grafana OSS + AI Pipeline Polling + optional Publisher), or run any individual step (offline 7-day demo, scenario generator, diagnostics, `pytest`).
- CLI flags: `SEE_DC_Platform.exe --status`, `--test`, `--help`.
- Recompile anytime from source using `.\launcher\build_exe.ps1` (uses Windows built-in `csc.exe`, zero extra bloat).

### 1. Prerequisites & Environment Setup
```powershell
cd D:\NTI_Project\Dataset\SEE_DC_Platform
uv sync --python 3.12 --extra dev
Copy-Item .env.example .env   # then fill in DATABASE_URL and MQTT credentials (never commit .env!)
```
> *Note:* `config/settings.py` automatically falls back to `../iot_db/.env` if `.env` is absent, without copying secrets.

### 2. Run Tests & Verify Figures
```powershell
uv run pytest -v                                              # 3/3 core unit tests
uv run python -m evaluation.generate_rl_architecture_figures  # regenerates all 8 PNG+SVG figures
```

### 3. Generate a 7-Day Simulated Scenario
```powershell
uv run python -m scenario_generator.generator --scenario-id sim_1w_demo_001 --days 7
```

### 4. Run the Offline 3-Model Pipeline (No MQTT Required)
```powershell
uv run python -m pipeline.orchestrator --scenario-id sim_1w_demo_001 --offline-jsonl scenario_generator\scenarios\sim_1w_demo_001.jsonl
```

### 5. Live MQTT Ingestion (Choose Broker: `hivemq` or `local`)
```powershell
# Terminal 1 — Start subscriber (prompts for hivemq vs local if --broker omitted)
uv run python -m backend.mqtt_subscriber --broker hivemq   # or --broker local

# Terminal 2 — Publish scenario or exact sample_gateway_tick.json
uv run python -m mqtt.publisher --file scenario_generator\scenarios\sim_1w_demo_001.jsonl --broker hivemq

# Terminal 3 — Process newly arrived ticks in Supabase (idempotent)
uv run python -m pipeline.orchestrator --scenario-id sim_1w_demo_001
```
*(Optional local Mosquitto broker on Windows: `C:\Program Files\mosquitto\mosquitto.exe -c mqtt\configuration\mosquitto_local.conf -v`)*

### 6. Start Read-Only FastAPI Service
```powershell
uv run uvicorn backend.api.main:app --host 127.0.0.1 --port 8000
```
Routes: `/health`, `/db/counts`, `/scenarios`, `/scenarios/{scenario_id}/summary`, `/live/latest`, `/docs`.

### 7. Grafana Setup (Portable OSS)
Launch portable Grafana OSS provisioned with your existing Supabase PostgreSQL database and both dashboards (`Live Monitoring` & `Historical & Weekly Scenario Analysis`):
```powershell
.\grafana\start_grafana.ps1 -OpenBrowser
```
- Or select option **`[7]`** (or **`[1]` Full Live Stack**) inside **`SEE_DC_Platform.exe`**.
- Opens `http://127.0.0.1:3000/d/see-dc-live-v1` directly (**no login page required** — anonymous localhost-only access bound strictly to `127.0.0.1`).
- You can also mount `grafana/provisioning/` and `grafana/dashboards/` into any Docker/Linux Grafana instance by supplying `SUPABASE_DB_HOST`, `SUPABASE_DB_PORT`, `SUPABASE_DB_NAME`, `SUPABASE_DB_USER`, `SUPABASE_DB_PASSWORD`, and `SEE_DC_DASHBOARDS_DIR`.

---

## Part H — Database Schema & MQTT Contract

Additive migration [`database/migrations/001_extend_for_platform.sql`](database/migrations/001_extend_for_platform.sql) is **already applied** to the existing Supabase PostgreSQL database without dropping or altering existing records (`servers_meta=120`, `cooling_units_meta=6`, `chiller_units_meta=1`, `facility_telemetry=12`, `cooling_unit_telemetry=72`, `server_telemetry=1440`):
- **Added tables:** `scenarios`, `processing_state`, `hotspot_predictions`, `anomaly_predictions`, `rl_decisions`, `scenario_summaries` (RLS enabled).
- **Added columns on existing tables:** `scenario_id`, `is_simulated` (`facility_telemetry`).
- **Grafana views:** `v_grafana_latest_rl`, `v_grafana_latest_hotspots`, `v_grafana_active_anomalies`, `v_grafana_daily_energy`.
- **MQTT topic:** `dc/gateway/tick` (supports both platform scenario ticks **and** exact raw ticks without `scenario_id`/`is_simulated` — `parse_tick()` assigns defaults `historical_replay_live` or `sim_live_stream`).

---

## Part I — Limitations, Open Gaps & Future Work

See [`docs/VERIFICATION_GAPS.md`](docs/VERIFICATION_GAPS.md) for the full audited list:
1. Missing per-CRAC wattmeters (`logics_Tot_cdz_kw` is hall aggregate only).
2. Missing verified CRAC floor coordinates (`cooling_units_meta.{x_m,y_m,z_m}` are `NULL`).
3. Uncalibrated `schneider_Portata_1` units.
4. No real BMS write-command validation (decision-support only).
5. Split (16+2) trained with single seed (`44`); multi-seed runs & per-generation CSV archives recommended.
6. Model 1 & Model 3 outputs are not yet coupled into the RL observation or reward.
7. Grafana runtime is provisioned as JSON/YAML files (no local Grafana/Docker installed).

---

## Part K — Documentation Sources & Verification
- **Hotspot metrics:** `models/hotspot_detection/artifacts/metrics_summary.json` (generated by `train_hotspot_model.py`).
- **Anomaly metrics & manifest:** `team_data_v2/02_for_Youmna_Model2_Cooling_and_Model3_Anomaly/AnomalyDetection/model3_results_final/{final_model_report.txt,model_manifest.json}`.
- **RL benchmark:** `physics_sim_rl/results_v2/crac_chiller_level/table_crac_chiller_comparison.csv`.
- **7-day offline run:** `evaluation/outputs/sim_1w_demo_001_summary.json`.
- **Presentation brief:** [`docs/DOCTOR_TECHNICAL_BRIEF.md`](docs/DOCTOR_TECHNICAL_BRIEF.md).
- **Gaps & caveats:** [`docs/VERIFICATION_GAPS.md`](docs/VERIFICATION_GAPS.md).
