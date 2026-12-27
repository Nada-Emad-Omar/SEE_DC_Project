"""Read-only FastAPI Backend for SEE DC Integrated Digital Twin Platform.

Exposes status, scenario summaries, and latest outputs from Supabase.
NOTE: Intentionally NO BMS/actuator write endpoints — simulation & decision-support only!
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException

from backend import supabase_client as db
from config.settings import FC_CAPABLE_CRACS, MIN_FAN_SPEED_PCT, NO_FC_CRACS

app = FastAPI(
    title="SEE DC Integrated Digital Twin API",
    version="1.0.0",
    description="Decision-support API for Hotspot Detection, Dual-Task Anomaly Detection, and Split CRAC + Chiller RL (16+2).",
)


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "mode": "simulation_decision_support_only",
        "rl_architecture": "Split CRAC + Chiller RL (16+2 actions)",
        "hardware_constraints": {
            "fan_min_pct": MIN_FAN_SPEED_PCT,
            "fc_capable_cracs": list(FC_CAPABLE_CRACS),
            "no_fc_cracs": list(NO_FC_CRACS),
        },
    }


@app.get("/db/counts")
def db_counts() -> dict:
    return db.fetch_table_counts()


@app.get("/scenarios")
def list_scenarios() -> list[dict]:
    return db.fetch_scenario_list()


@app.get("/scenarios/{scenario_id}/summary")
def scenario_summary(scenario_id: str) -> dict:
    row = db.fetch_scenario_summary(scenario_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"No summary found for scenario_id='{scenario_id}'.")
    return row


@app.get("/live/latest")
def live_latest() -> dict:
    with db.db_conn(autocommit=True) as conn:
        with conn.cursor() as cur:
            res = {}
            for view in ("latest_facility", "latest_site_weather", "v_grafana_latest_rl"):
                cur.execute(f"SELECT * FROM public.{view};")
                cols = [d.name for d in cur.description]
                row = cur.fetchone()
                res[view] = dict(zip(cols, row)) if row else None
            return res
