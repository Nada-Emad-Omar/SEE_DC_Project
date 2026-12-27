# SEE DC Digital Twin Platform — Technical Brief for Dr. Roaa

A concise, evidence-based technical summary of our integrated Data Center Digital Twin platform (**SEE DC Platform**), designed for presentation and defense.

---

## 1. The Problem We Solve
Data centers consume a large share of electricity on cooling because operators rely on conservative static setpoints (e.g., locked `16.0 °C` chilled-water supply in Marconi100) to avoid overheating servers. At the same time, localized rack hotspots and silent equipment faults can trigger hardware throttling or unnecessary power surges. **SEE DC Platform** transforms raw 5-minute data center telemetry into **forecasting, fault alerting, and energy-saving cooling recommendations** inside one reproducible, non-destructive digital twin.

> **Key Integrity Statement:** This is a **simulation and decision-support platform** — it never sends write commands to real BMS/PLC hardware. All reported energy savings are **simulated cooling-plant estimates**, not measured real-world savings.

---

## 2. Why We Use Three AI Models
No single model solves forecasting, fault detection, and control optimization simultaneously:

| Model | Role | Plain-Technical Description |
|---|---|---|
| **Hotspot Detection (Model 1)** | *Look ahead* | Monotone **LightGBM Huber** regressor (`61` features) forecasting each server's intake temperature **`+15 min` and `+60 min` ahead**, flagging ASHRAE hotspots (`≥ 27 °C` WARN, `≥ 30 °C` CRIT). |
| **Anomaly Detection (Model 3)** | *Watch for faults* | Dual-task detector: **Task 1 (`Ensemble_PCA_Context`)** scores `15` server features for hardware/thermal anomalies; **Task 2 (`CatBoost_Residual`)** compares actual vs. expected cooling-plant power using `21` features (`30 min` rolling context). |
| **Split CRAC + Chiller RL (16+2)** | *Optimize safely* | Two decoupled neural policies (**`16` CRAC actions + `2` shared CHW actions**) trained with Diagonal-CMA inside a **5-Phase Physics Simulator**, guarded by an independent **Hard-Constraint Safety Shield**. |

All three models run in parallel on the shared telemetry stream stored in **Supabase (PostgreSQL)** via **MQTT** (`dc/gateway/tick`), with idempotent checkpointing (`processing_state`) and Grafana dashboards.

---

## 3. How the Physics Simulator Supports Safe Optimization
Because you cannot safely train RL directly on a live supercomputer, we calibrated a **coupled 5-Phase Physics Simulator (v2)** strictly on training telemetry:
- **Phase 1 (Rack RC + GPU):** Independent mean (`T_avg`), hotspot (`T_max`), and GPU die (`T_gpu`) thermal ODEs across the 6 monitored racks (`[9, 10, 25, 26, 41, 42]`).
- **Phase 2 (Two-Stage Air Loop):** Prevents a fake "super-fan" loophole by calibrating coil terms at `fan == 60%` (`75.7%` of training data) and bounding `c_fan_sup ≤ 2.0 °C`.
- **Phase 3 (CRAC Fan & DX Power):** Cubic fan affinity law + DX compressor model calibrated against the real `logics_Tot_cdz_kw` sub-meter.
- **Phase 4 (CHW Loop & Chiller):** Pump power + Carnot-lift chiller COP model calibrated against real `logics_Tot_chiller_kw` and `logics_Tot_qpompe_kw`.
- **Independent Safety Shield:** Enforces hardware bounds (`fan ≥ 60%`, `fc_cdz5..6 ≡ 0`), outdoor weather gates (`T_out ≤ 18 °C` and `≤ T_chw_sup - 1 °C`), slew limits, and a **3-step thermal lookahead** (`T_max ≤ 30.0 °C`).

---

## 4. Why We Chose Split CRAC + Chiller RL (16+2)

Rather than forcing one monolithic network to control all 18 outputs at once—or limiting control to one hall-wide average—we benchmarked **Hall-level (5)**, **CRAC-only (16)**, **Chiller-only (2)**, **Split (16+2)**, and **Joint (18)** architectures under **identical grounded hardware bounds** (`fan ≥ 60%`, `cdz5–6` free cooling locked to `0.0`).

![Architecture Comparison](figures/rl_architecture/01_architecture_comparison.png)

![Simulated Cooling-Plant Energy Saving](figures/rl_architecture/02_energy_saving_comparison.png)

![Cooling Energy Component Breakdown](figures/rl_architecture/03_energy_component_breakdown.png)

![Decision Matrix](figures/rl_architecture/07_decision_matrix.png)

**Summary of the engineering choice:**
- **Strong saving near the top:** Split RL (16+2) achieved **`+5.68%` (`4,770.8 kWh`)** simulated cooling-plant savings over the `280.58 h` unseen test split — beating **CRAC-only (`+4.56%`)**, **Joint 18-action (`+4.72%`)**, and **PID (`+0.12%`)**, and sitting only **`0.25 pp`** behind centralized Hall-level (`+5.93%`).
- **Modularity & granularity:** Split separates the **16 air-side CRAC decisions** (`cdz1–cdz6` fan/comp; `cdz1–4` free cooling) from the **2 shared water-side CHW decisions** (`chw_sup_c`, `chw_flow_raw`), matching real facility engineering boundaries.
- **How it saves energy (Fig 3):** Cuts DX compressor energy sharply (`5,589.9 → 2,645.0 kWh`) and lowers chiller lift (`65,729.1 → 63,191.3 kWh` by raising mean CHW supply from `16.56 °C` to `17.23 °C`), outweighing modest increases in fan (`+217 kWh`) and pump (`+495 kWh`) power — all with **`0` thermal violations** (`peak 29.75 °C` vs Historical `30.15 °C` with `55` violations).
- **Honest framing:** Hall-level currently leads by `+0.25 pp` (`5.93%` vs `5.68%`). Split (16+2) is our **selected development architecture** for granularity and modularity — *not* yet claimed as a universal winner.

---

## 5. How the `+5.68%` Saving Was Obtained (Exact Formula)
Over the exact same `280.58 h` (`3,367` × 5-min test steps), initial states, IT loads, and outdoor weather:
- **Baseline (Historical Operator actions simulated on Physics Sim v2):** `84,039.0 kWh`
- **Split CRAC + Chiller RL (16+2, post-shield actions on Physics Sim v2):** `79,268.2 kWh`
- **Saved Energy:** `84,039.0 - 79,268.2 = 4,770.8 kWh`
- **Saving (%):** `(4,770.8 / 84,039.0) × 100 = 5.68%` *(cooling-plant only; whole-DC saving incl. fixed IT load `~218,909.4 kWh` is `~1.57%`)*

On our new **7-day end-to-end simulated demo scenario (`sim_1w_demo_001`, `168.0 h`, `2,016` ticks)**, Split RL achieved **`+3.87%` (`2,116.06 kWh`)** simulated cooling-plant saving (`+1.13%` whole-DC) with **`0` thermal violations**.

---

## 6. What Is Validated vs. Still Simulated / Assumed

| Category | Status | Evidence |
|---|---|---|
| Hotspot `+15m` / `+60m` forecasting | **Validated (offline test)** | MAE `0.2785 °C` / `0.4384 °C`, Rack Hotspot F1 `0.9789` / `0.9688` |
| Anomaly Task 1 (Server) | **Validated (real fault CV + synthetic test)** | Server-833 real fan-fault recall `1.000`; Test F1 `0.9409`, FPR `0.0056` |
| Anomaly Task 2 (Cooling Plant) | **Validated (in-distribution test)** | Test R² `0.9772`, MAE `13.83 kW`, F1 `0.9764` *(unseen-season R² `-0.0780` caveat)* |
| End-to-end platform ingestion & storage | **Validated** | Additive Supabase migration live; `parse_tick` handles exact raw 20-server ticks; 7-day 3-model pipeline passes (`0` errors) |
| Split RL energy savings (`+5.68%`) | **Simulated (Sim-vs-Sim)** | Audited v2 physics simulator, not real-world hardware actuation |
| Per-CRAC individual power (kWh) | **Not measured** | Missing unit wattmeters — only hall aggregate `logics_Tot_cdz_kw` exists |
| CHW flow physical units | **Assumed / normalized** | `schneider_Portata_1` has no verified L/s or m³/h conversion factor |

---

## 7. Five Likely Technical Questions & Evidence-Based Answers

**Q1. Why didn't you pick Hall-level RL since it got `5.93%` vs Split's `5.68%`?**  
> Hall-level applies one shared fan/compressor/free-cooling command to all six CRACs, ignoring Marconi100's asymmetric hardware (`cdz1–4` have free cooling; `cdz5–6` do not) and offering no path to future unit-level dispatch or fault isolation. Split gives up only `0.25 pp` in simulation while separating `16` per-CRAC actions from `2` shared CHW actions—and outperforms monolithic Joint 18-action (`+4.72%`) because two smaller action spaces optimize more reliably.

**Q2. Is the `5.68%` saving measured on the real data center?**  
> No—it is a **Sim-vs-Sim cooling-plant saving** computed over `280.58 h` of unseen test disturbances using identical physics, IT load, weather, and initial conditions for both Historical Operator and Split RL. Previous `8.23%` numbers came from allowing `fan ≥ 45%` and `fc ≤ 1.0`, which violated observed hardware limits (`fan ≥ 60%`, `fc_max = 4/6`). We tightened those bounds so the `5.68%` is hardware-grounded.

**Q3. Can you prove how much energy each individual CRAC unit (`cdz1..cdz6`) saved?**  
> Not directly as a measured quantity—because Marconi100 only has a single hall-level CRAC power meter (`logics_Tot_cdz_kw`), and regularized per-CRAC regression suffers collinearity (`cdz6 fan@60% = 0.000 kW`). We therefore report aggregate cooling-plant energy and explicitly label component decompositions (fan, DX, chiller, pump) as **model-estimated**, never measured.

**Q4. Why did the Safety Shield intervene `1,725` times in `3,367` steps? Doesn't that mean RL didn't learn safely?**  
> It means the policy frequently proposes aggressive ramp steps or free-cooling requests during borderline weather, which the independent Safety Shield safely clamps (weather gate, slew limits, or `0.25 °C` lookahead margin). Importantly, the policy achieved **`0` thermal violations** (vs `55` historical) with `peak T_max = 29.75 °C`. We now log per-reason shield counts in Supabase `rl_decisions` going forward (noted in `VERIFICATION_GAPS.md`) so future training can penalize specific interventions more precisely.

**Q5. How do the Hotspot and Anomaly models handle missing fields or cross-season drift?**  
> Both wrappers impute missing fields (e.g., on minimal 20-server live MQTT ticks omitting `ganglia_mem_used_pct`) using **train-only medians**—never future data. For cross-season drift, we openly report in `final_model_report.txt` that Task 2 CatBoost achieves `R² = 0.9772` when all 4 seasons are represented in training, but drops to `-0.0780` under unseen-season Walk-Forward splits, indicating periodic seasonal recalibration is needed in production.

---

## 8. Two-Minute Oral Presentation Script

> *"Our project, **SEE DC Platform**, turns raw 5-minute data center telemetry from the Marconi100 supercomputer into a complete Digital Twin for **thermal forecasting, fault detection, and safe cooling optimization**. Data flows through MQTT into our existing Supabase PostgreSQL database, where three specialized AI models run in parallel—without touching real BMS controls.*
>
> *First, **Model 1** is a physics-constrained monotone LightGBM model that forecasts each server's intake temperature 15 and 60 minutes ahead, achieving a test MAE of **0.28 °C** and rack hotspot F1 of **0.98**. Second, **Model 3** is a dual-task anomaly detector: it catches abnormal servers like real fan faults on server 833 with **100% recall** and **0.56% false-positive rate**, and detects cooling-plant power anomalies with **R² = 0.98** in-distribution.*
>
> *Third, for cooling optimization, we selected **Split CRAC + Chiller RL (16+2 actions)**—separating 16 individual CRAC air-side commands from 2 shared chilled-water plant commands, wrapped by an independent Safety Shield that strictly enforces Marconi100's real hardware limits: fan speeds at least 60% and free cooling only on CRACs 1 through 4. Over 280.58 hours of unseen test data in our calibrated 5-phase physics simulator, Split RL achieved **5.68% simulated cooling-plant savings**—nearly matching centralized Hall-level control at 5.93%, beating monolithic 18-action Joint RL at 4.72% and PID at 0.12%, with **zero thermal violations** compared to 55 in historical operation.*
>
> *We validated the full software pipeline on a 7-day simulated scenario of 2,016 ticks—catching injected rack hotspots, server fan faults, and plant surges while saving **3.87% simulated cooling energy** safely. We are transparent that these savings are simulated rather than field-measured, and that individual CRAC wattmeters and calibrated flow units remain hardware gaps for future deployment."*
