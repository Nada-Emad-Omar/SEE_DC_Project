"""Train and save the faithful Model 1 Hotspot Detection / Temperature Forecaster.

Strictly reuses the exact dataset, schema, monotone constraints, train/val/test
split, and Huber LightGBM + XGBoost setup from:
  team_data_v2/01_for_Nada_Model1_Temp_and_MPC/train_eval_model1_v2.py
(Original file is NEVER modified.)

Outputs saved inside SEE_DC_Platform/models/hotspot_detection/artifacts/:
  - model1_hotspot_bundle.joblib   (15m & 60m monotone LightGBM models + metadata)
  - metrics_summary.json           (actual val & frozen test metrics!)
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.metrics import (
    f1_score,
    mean_absolute_error,
    precision_score,
    r2_score,
    recall_score,
    root_mean_squared_error,
)

from config.settings import HOTSPOT_WARN_C, get_paths

OUT_DIR = Path(__file__).resolve().parent / "artifacts"
MODEL_VERSION = "model1_lgbm_mono_perunit_v1"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    paths = get_paths()

    with paths["model1_schema"].open("r", encoding="utf-8") as f:
        schema = json.load(f)

    feature_cols: list[str] = list(schema["feature_cols_per_unit_crac"])
    mono_cst: list[int] = list(schema["recommended_monotone_per_unit"])
    assert len(feature_cols) == len(mono_cst)

    df = pd.read_parquet(
        paths["model1_parquet"],
        columns=feature_cols + ["split", "year_month", "ts", "rack_id", "server_id",
                                "target_delta_15m", "target_temp_15m",
                                "target_delta_60m", "target_temp_60m"],
    )
    for c in feature_cols:
        df[c] = df[c].astype(np.float32)

    tr_mask = df["split"] == "train"
    train_medians = {c: float(df.loc[tr_mask, c].median()) for c in feature_cols}
    df[feature_cols] = df[feature_cols].fillna(train_medians)

    # Exact train-only winsorization matching train_eval_model1_v2.py
    clip_cols = [
        "ganglia_load_one", "derived_power_per_fan_rpm", "ipmi_p_power_w",
        "ganglia_gpu_power_sum_w", "ipmi_ps_input_power_w",
    ]
    clip_bounds: dict[str, tuple[float, float]] = {}
    for c in clip_cols:
        lo = float(df.loc[tr_mask, c].quantile(0.001))
        hi = float(df.loc[tr_mask, c].quantile(0.999))
        clip_bounds[c] = (lo, hi)
        df[c] = df[c].clip(lo, hi)

    models: dict[int, lgb.LGBMRegressor] = {}
    metrics_rows = []
    t_all = time.perf_counter()

    for hz_min, delta_col, abs_col in [(15, "target_delta_15m", "target_temp_15m"), (60, "target_delta_60m", "target_temp_60m")]:
        sub = df.dropna(subset=[delta_col]).copy()
        tr = sub[sub["split"] == "train"]
        va = sub[sub["split"] == "val"]
        te = sub[sub["split"] == "test"]

        y_tr = tr[delta_col].to_numpy(dtype=np.float32)
        y_va = va[delta_col].to_numpy(dtype=np.float32)
        t0 = time.perf_counter()
        model = lgb.LGBMRegressor(
            objective="huber",
            alpha=0.6,
            n_estimators=1200,
            learning_rate=0.05,
            num_leaves=63,
            max_depth=-1,
            min_child_samples=120,
            subsample=0.8,
            subsample_freq=1,
            colsample_bytree=0.8,
            reg_alpha=1.0,
            reg_lambda=5.0,
            monotone_constraints=mono_cst,
            random_state=42,
            n_jobs=-1,
            verbose=-1,
        )
        model.fit(
            tr[feature_cols], y_tr,
            eval_set=[(va[feature_cols], y_va)],
            eval_metric="mae",
            callbacks=[lgb.early_stopping(50, verbose=False)],
        )
        fit_s = round(time.perf_counter() - t0, 2)
        models[hz_min] = model

        for split_name, part in [("val", va), ("test", te)]:
            p_delta = model.predict(part[feature_cols]).astype(np.float64)
            amb = part["ipmi_ambient"].to_numpy(dtype=np.float64)
            y_true = part[abs_col].to_numpy(dtype=np.float64)
            y_pred = amb + p_delta
            ht_true = (y_true >= HOTSPOT_WARN_C).astype(int)
            ht_pred = (y_pred >= HOTSPOT_WARN_C).astype(int)

            ev = part[["ts", "rack_id"]].copy()
            ev["yt"] = y_true
            ev["yp"] = y_pred
            rk = ev.groupby(["ts", "rack_id"], observed=True).agg(true_max=("yt", "max"), pred_max=("yp", "max"))
            rk_ht_t = (rk["true_max"] >= HOTSPOT_WARN_C).astype(int)
            rk_ht_p = (rk["pred_max"] >= HOTSPOT_WARN_C).astype(int)

            row = {
                "horizon_min": hz_min,
                "split": split_name,
                "n_rows": int(len(y_true)),
                "best_iter": int(model.best_iteration_ or 0),
                "fit_s": fit_s,
                "mae_c": round(float(mean_absolute_error(y_true, y_pred)), 4),
                "rmse_c": round(float(root_mean_squared_error(y_true, y_pred)), 4),
                "r2_temp": round(float(r2_score(y_true, y_pred)), 4),
                "r2_delta": round(float(r2_score(part[delta_col].to_numpy(float), p_delta)), 4),
                "hotspot_precision": round(float(precision_score(ht_true, ht_pred, zero_division=0)), 4),
                "hotspot_recall": round(float(recall_score(ht_true, ht_pred, zero_division=0)), 4),
                "hotspot_f1": round(float(f1_score(ht_true, ht_pred, zero_division=0)), 4),
                "rack_max_mae_c": round(float(mean_absolute_error(rk["true_max"], rk["pred_max"])), 4),
                "rack_hotspot_f1": round(float(f1_score(rk_ht_t, rk_ht_p, zero_division=0)), 4),
            }
            metrics_rows.append(row)
            print(f"[Model1 +{hz_min:2d}m | {split_name:4s}] MAE={row['mae_c']:.4f} C | R2={row['r2_temp']:.4f} | "
                  f"HtF1={row['hotspot_f1']:.4f} | RackMax_MAE={row['rack_max_mae_c']:.4f} C | RackHtF1={row['rack_hotspot_f1']:.4f}")

    bundle = {
        "model_version": MODEL_VERSION,
        "feature_cols": feature_cols,
        "monotone_constraints": mono_cst,
        "train_medians": train_medians,
        "clip_bounds": clip_bounds,
        "hotspot_warn_c": HOTSPOT_WARN_C,
        "hotspot_crit_c": 30.0,
        "horizons_min": [15, 60],
        "models": models,
        "trained_from_script": "team_data_v2/01_for_Nada_Model1_Temp_and_MPC/train_eval_model1_v2.py",
        "metrics": metrics_rows,
    }
    bundle_path = OUT_DIR / "model1_hotspot_bundle.joblib"
    joblib.dump(bundle, bundle_path, compress=3)

    summary = {
        "model_version": MODEL_VERSION,
        "algorithm": "LightGBM Regressor (objective=huber, alpha=0.6, monotone_constraints)",
        "feature_count": len(feature_cols),
        "hotspot_warn_c": HOTSPOT_WARN_C,
        "hotspot_crit_c": 30.0,
        "total_train_s": round(time.perf_counter() - t_all, 2),
        "metrics": metrics_rows,
        "artifact_path": str(bundle_path),
    }
    (OUT_DIR / "metrics_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Saved Hotspot bundle -> {bundle_path} ({bundle_path.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
