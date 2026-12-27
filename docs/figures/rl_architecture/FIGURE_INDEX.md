# RL Architecture Visual Analytics — Figure Index

All figures generated reproducibly by `evaluation/generate_rl_architecture_figures.py` directly from actual benchmark CSVs (no manually altered numbers). Both PNG (200 DPI) and SVG exports are saved in this folder.

| # | File | What It Shows | Technical Argument Supported |
|---:|---|---|---|
| 1 | `01_architecture_comparison.{png,svg}` | Side-by-side structural diagram of Hall (5), CRAC-only (16), **Split (16+2, selected)**, and Joint (18) RL. | Visualizes modularity (2 decoupled agents vs 1 monolithic agent) and hardware constraint (`fc5–6=0`). |
| 2 | `02_energy_saving_comparison.{png,svg}` | Bar chart of simulated cooling-plant energy saving vs Historical baseline (`280.58 h` test split). | Shows Split (`5.68%`) closely matches Hall-level (`5.93%`) while beating CRAC-only (`4.56%`) and Joint (`4.72%`). |
| 3 | `03_energy_component_breakdown.{png,svg}` | Stacked bar chart splitting cooling energy into Fan, DX Compressor, Base, Pump, Chiller, and Aux. | Explains **where** savings come from (DX cut + chiller gain outweighing small pump increase). |
| 4 | `04_thermal_safety_comparison.{png,svg}` | Separate-axis comparison of Peak `T_max`, Thermal Violations, and Total Violations. | Clarifies `0` thermal violations ≠ `0` total violations (weather-gate FC slew events). |
| 5 | `05_complexity_vs_performance.{png,svg}` | Action dimension & agent count vs simulated energy saving. | Proves more actions ≠ better optimization; modular 16+2 outperforms monolithic 18. |
| 6 | `06_safety_shield_analysis.{png,svg}` | Raw and per-1,000-step Safety Shield intervention counts. | Tracks how autonomously each policy respects hard limits without external overrides. |
| 7 | `07_decision_matrix.{png,svg}` | Structured engineering + empirical decision matrix. | Transparently documents why Split 16+2 was selected for development without hiding Hall-level's +0.25 pp lead. |
| 8 | `08_training_convergence_multiseed.{png,svg}` | Multi-seed validation convergence curve from archived `sa_rl_training_history.csv`. | Demonstrates Diagonal-CMA training stability across 3 seeds *(explicitly notes Split 16+2 per-gen CSV was not archived)*. |
