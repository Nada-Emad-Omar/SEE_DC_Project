"""Build the 3-page executive-grade Grafana 11.4 suite for SEE DC Digital Twin.

Pages:
  1. see_dc_live_monitoring.json       (see-dc-live-v1)  -> Real-Time Monitor
  2. see_dc_ai_intelligence.json       (see-dc-ai-v1)    -> AI Predictions & Decisions
  3. see_dc_historical_scenarios.json  (see-dc-hist-v1)  -> History & Energy Reports

Design principles:
  - Crystal-clear, intuitive to any viewer (executive, professor, or operator)
  - Zero Safety Shield Audit clutter
  - Consistent refined dark palette (emerald savings, sky/indigo cooling, amber 27°C warn, red 32°C A1 max)
  - Explicit ASHRAE TC 9.9 standard (Recommended 18–27 °C | Class A1 Allowable 32 °C)
  - One-click tab navigation across all 3 pages + All Data / Sep 2021 Real / Dec 2026 Demo presets
"""

from __future__ import annotations

import json
from pathlib import Path

DS = {"type": "postgres", "uid": "SEE_DC_Supabase_Postgres"}
OUT_DIR = Path(__file__).resolve().parent / "dashboards"

# Consistent refined color palette
C_BLUE   = "#38BDF8"  # sky blue (fans / cooling / air)
C_INDIGO = "#818CF8"  # indigo (chiller / total / baseline)
C_GREEN  = "#22C55E"  # emerald (optimal / savings / healthy)
C_TEAL   = "#14B8A6"  # teal (efficiency / RL optimized)
C_AMBER  = "#F59E0B"  # amber (ASHRAE 27°C rec upper / warning)
C_RED    = "#EF4444"  # coral red (ASHRAE 32°C A1 limit / critical)
C_SLATE  = "#94A3B8"  # muted slate (reference / baseline)
C_PURPLE = "#A78BFA"  # soft violet (total facility)

FAC_FILTER = (
    "('$scenario' = 'ALL' "
    "OR ('$scenario' = 'LEGACY' AND scenario_id IS NULL) "
    "OR scenario_id = '$scenario')"
)
SCEN_FILTER = "('$scenario' = 'ALL' OR scenario_id = '$scenario')"


def pg_target(sql: str, fmt: str = "table", ref: str = "A") -> dict:
    return {
        "refId": ref,
        "datasource": DS,
        "rawSql": sql,
        "rawQuery": True,
        "format": fmt,
        "editorMode": "code",
    }


def section_row(pid: int, title: str, y: int) -> dict:
    return {
        "id": pid,
        "type": "row",
        "title": title,
        "collapsed": False,
        "gridPos": {"x": 0, "y": y, "w": 24, "h": 1},
        "panels": [],
    }


def top_nav(pid: int, active: str) -> dict:
    # Subtle, executive-clean tab bar using native Markdown (safe, no HTML sanitization issues)
    live_link = "**`● Real-Time Monitor`**" if active == "live" else "[Real-Time Monitor](/d/see-dc-live-v1?from=2026-11-30T23:00:00Z&to=2026-12-08T01:00:00Z&var-scenario=sim_1w_demo_001)"
    ai_link   = "**`● AI Predictions & Decisions`**" if active == "ai" else "[AI Predictions & Decisions](/d/see-dc-ai-v1?from=2026-11-30T23:00:00Z&to=2026-12-08T01:00:00Z&var-scenario=sim_1w_demo_001)"
    hist_link = "**`● History & Energy Reports`**" if active == "hist" else "[History & Energy Reports](/d/see-dc-hist-v1?from=2021-01-01T00:00:00Z&to=2027-01-01T00:00:00Z&var-scenario=ALL)"

    if active == "live":
        sub = "Live facility power, rack temperatures, and cooling units — *decision-support view (no hardware write commands)*."
        h = 3
    elif active == "ai":
        sub = (
            "**Thermal Forecast** *(15 & 60 min ahead)*  ·  "
            "**Fault Detection** *(server & plant health)*  ·  "
            "**Cooling Optimizer** *(AI-recommended CRAC & chilled-water settings — simulated)*"
        )
        h = 3
    else:
        sub = (
            "**Quick Jump:**  "
            "[All Data (2021–2027)](/d/see-dc-hist-v1?from=2021-01-01T00:00:00Z&to=2027-01-01T00:00:00Z&var-scenario=ALL)  ·  "
            "[Sep 2021 Real Marconi100](/d/see-dc-hist-v1?from=2021-09-29T09:00:00Z&to=2021-09-29T12:00:00Z&var-scenario=LEGACY)  ·  "
            "[Dec 2026 7-Day Demo](/d/see-dc-hist-v1?from=2026-11-30T23:00:00Z&to=2026-12-08T01:00:00Z&var-scenario=sim_1w_demo_001)"
        )
        h = 3

    md = f"## SEE DC Digital Twin &nbsp;&nbsp; {live_link} &nbsp;&nbsp; {ai_link} &nbsp;&nbsp; {hist_link}\n{sub}"
    return {
        "id": pid,
        "type": "text",
        "title": "",
        "transparent": True,
        "gridPos": {"x": 0, "y": 0, "w": 24, "h": h},
        "options": {"mode": "markdown", "content": md},
    }


def kpi_card(
    pid: int,
    title: str,
    sql: str,
    x: int,
    y: int,
    w: int,
    h: int = 4,
    unit: str = "none",
    decimals: int | None = 1,
    color_mode: str = "value",
    graph_mode: str = "area",
    steps: list[dict] | None = None,
    description: str = "",
    mappings: list[dict] | None = None,
    no_value: str = "—",
    text_mode: str = "auto",
) -> dict:
    defaults: dict = {
        "unit": unit,
        "noValue": no_value,
        "thresholds": {"mode": "absolute", "steps": steps or [{"color": C_BLUE, "value": None}]},
    }
    if decimals is not None:
        defaults["decimals"] = decimals
    if mappings:
        defaults["mappings"] = mappings
    return {
        "id": pid,
        "type": "stat",
        "title": title,
        "description": description,
        "datasource": DS,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "fieldConfig": {"defaults": defaults, "overrides": []},
        "options": {
            "colorMode": color_mode,
            "graphMode": graph_mode,
            "justifyMode": "center",
            "orientation": "auto",
            "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
            "textMode": text_mode,
            "wideLayout": True,
        },
        "targets": [pg_target(sql, fmt="table")],
    }


def area_chart(
    pid: int,
    title: str,
    description: str,
    sql: str,
    x: int,
    y: int,
    w: int,
    h: int = 8,
    unit: str = "none",
    fill: int = 16,
    stack: str = "none",
    overrides: list[dict] | None = None,
    thresh_steps: list[dict] | None = None,
    thresh_mode: str = "off",
    ymin: float | None = None,
    ymax: float | None = None,
    legend_calcs: list[str] | None = None,
    no_value: str = "No readings for this period — try switching Scenario (top-left) or time range.",
) -> dict:
    defaults: dict = {
        "unit": unit,
        "noValue": no_value,
        "custom": {
            "drawStyle": "line",
            "lineInterpolation": "smooth",
            "lineWidth": 2,
            "fillOpacity": fill,
            "gradientMode": "opacity",
            "spanNulls": True,
            "showPoints": "auto",
            "pointSize": 4,
            "stacking": {"mode": stack, "group": "A"},
            "thresholdsStyle": {"mode": thresh_mode},
            "axisBorderShow": False,
        },
    }
    if ymin is not None:
        defaults["min"] = ymin
    if ymax is not None:
        defaults["max"] = ymax
    if thresh_steps:
        defaults["thresholds"] = {"mode": "absolute", "steps": thresh_steps}
    return {
        "id": pid,
        "type": "timeseries",
        "title": title,
        "description": description,
        "datasource": DS,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "fieldConfig": {"defaults": defaults, "overrides": overrides or []},
        "options": {
            "legend": {"displayMode": "table", "placement": "bottom", "calcs": legend_calcs or ["lastNotNull", "mean", "max"]},
            "tooltip": {"mode": "multi", "sort": "desc"},
        },
        "targets": [pg_target(sql, fmt="time_series")],
    }


def bar_gauge_panel(
    pid: int,
    title: str,
    description: str,
    sql: str,
    x: int,
    y: int,
    w: int,
    h: int = 7,
    unit: str = "none",
    min_val: float = 0,
    max_val: float = 100,
    steps: list[dict] | None = None,
    orientation: str = "horizontal",
) -> dict:
    return {
        "id": pid,
        "type": "bargauge",
        "title": title,
        "description": description,
        "datasource": DS,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "fieldConfig": {
            "defaults": {
                "unit": unit,
                "min": min_val,
                "max": max_val,
                "decimals": 1,
                "thresholds": {"mode": "absolute", "steps": steps or [{"color": C_BLUE, "value": None}]},
            },
            "overrides": [],
        },
        "options": {
            "displayMode": "gradient",
            "orientation": orientation,
            "showUnfilled": True,
            "valueMode": "color",
            "namePlacement": "left",
            "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
        },
        "targets": [pg_target(sql, fmt="table")],
    }


def table_panel(
    pid: int,
    title: str,
    description: str,
    sql: str,
    x: int,
    y: int,
    w: int,
    h: int = 7,
    overrides: list[dict] | None = None,
    no_value: str = "No records found for this selection.",
    filterable: bool = False,
) -> dict:
    return {
        "id": pid,
        "type": "table",
        "title": title,
        "description": description,
        "datasource": DS,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "fieldConfig": {
            "defaults": {"noValue": no_value, "custom": {"align": "auto", "filterable": filterable}},
            "overrides": overrides or [],
        },
        "options": {"showHeader": True, "cellHeight": "sm", "footer": {"show": False}},
        "targets": [pg_target(sql, fmt="table")],
    }


def col_color(name: str, color: str, dash: list[int] | None = None, width: int | None = None) -> dict:
    props = [{"id": "color", "value": {"mode": "fixed", "fixedColor": color}}]
    if dash is not None:
        props.append({"id": "custom.lineStyle", "value": {"fill": "dash", "dash": dash}})
    if width is not None:
        props.append({"id": "custom.lineWidth", "value": width})
    return {"matcher": {"id": "byName", "options": name}, "properties": props}


def gauge_col(name: str, unit: str, max_v: float, steps: list[dict]) -> dict:
    return {
        "matcher": {"id": "byName", "options": name},
        "properties": [
            {"id": "unit", "value": unit},
            {"id": "min", "value": 0},
            {"id": "max", "value": max_v},
            {"id": "custom.cellOptions", "value": {"type": "gauge", "mode": "gradient"}},
            {"id": "thresholds", "value": {"mode": "absolute", "steps": steps}},
        ],
    }


def pill_col(name: str, mapping: dict) -> dict:
    return {
        "matcher": {"id": "byName", "options": name},
        "properties": [
            {"id": "custom.align", "value": "center"},
            {"id": "custom.cellOptions", "value": {"type": "color-background", "mode": "basic"}},
            {"id": "mappings", "value": [{"type": "value", "options": mapping}]},
        ],
    }


def scenario_var(default_val: str = "sim_1w_demo_001") -> dict:
    return {
        "name": "scenario",
        "label": "Dataset / Scenario",
        "type": "query",
        "datasource": DS,
        "query": (
            "SELECT 'ALL' AS __value, 'All Data (Combined)' AS __text "
            "UNION ALL SELECT 'LEGACY', 'Real Marconi100 (Sep 2021)' "
            "UNION ALL SELECT scenario_id, scenario_id FROM public.scenarios;"
        ),
        "refresh": 1,
        "current": {"selected": True, "text": default_val, "value": default_val},
        "includeAll": False,
        "multi": False,
        "sort": 0,
    }


# ==============================================================================
# PAGE 1: Real-Time Monitor (Clean, Executive Operations View)
# ==============================================================================
def build_realtime_monitor() -> dict:
    return {
        "uid": "see-dc-live-v1",
        "title": "SEE DC — Real-Time Monitor",
        "tags": ["see-dc", "realtime", "operations"],
        "timezone": "browser",
        "style": "dark",
        "time": {"from": "2026-11-30T23:00:00Z", "to": "2026-12-08T01:00:00Z"},
        "refresh": "30s",
        "schemaVersion": 39,
        "version": 3,
        "editable": True,
        "templating": {"list": [scenario_var("sim_1w_demo_001")]},
        "panels": [
            top_nav(1, "live"),
            section_row(2, "Facility At a Glance", y=3),
            kpi_card(
                3, "Total Power",
                f"SELECT logics_tot_kw AS value FROM public.facility_telemetry WHERE {FAC_FILTER} ORDER BY ts DESC LIMIT 1;",
                x=0, y=4, w=5, unit="kw", decimals=1, color_mode="value", graph_mode="area",
                steps=[{"color": C_PURPLE, "value": None}],
                description="Combined IT servers + cooling system electrical draw.",
            ),
            kpi_card(
                4, "Cooling Power",
                f"SELECT logics_cooling_power_kw AS value FROM public.facility_telemetry WHERE {FAC_FILTER} ORDER BY ts DESC LIMIT 1;",
                x=5, y=4, w=5, unit="kw", decimals=1, color_mode="value", graph_mode="area",
                steps=[{"color": C_BLUE, "value": None}],
                description="Total cooling plant power draw (CRACs + chillers + pumps).",
            ),
            kpi_card(
                5, "Efficiency (PUE)",
                f"SELECT logics_pue_calc AS value FROM public.facility_telemetry WHERE {FAC_FILTER} ORDER BY ts DESC LIMIT 1;",
                x=10, y=4, w=4, unit="none", decimals=2, color_mode="value", graph_mode="none",
                steps=[{"color": C_GREEN, "value": None}, {"color": C_AMBER, "value": 1.45}, {"color": C_RED, "value": 1.65}],
                description="Power Usage Effectiveness (Total / IT). Closer to 1.0 is better.",
            ),
            kpi_card(
                6, "Hottest Server Now",
                f"SELECT MAX(ipmi_ambient) AS value FROM public.server_telemetry "
                f"WHERE ts = (SELECT MAX(ts) FROM public.server_telemetry WHERE {FAC_FILTER}) AND {FAC_FILTER};",
                x=14, y=4, w=5, unit="celsius", decimals=1, color_mode="value", graph_mode="none",
                steps=[{"color": C_GREEN, "value": None}, {"color": C_AMBER, "value": 27}, {"color": C_RED, "value": 32}],
                description="ASHRAE TC 9.9: 18–27 °C Recommended | 32 °C Class A1 Allowable Max.",
            ),
            kpi_card(
                7, "Active System Alerts",
                f"SELECT COUNT(*) AS value FROM public.v_grafana_active_anomalies WHERE {SCEN_FILTER};",
                x=19, y=4, w=5, unit="none", decimals=0, color_mode="background_solid", graph_mode="none",
                steps=[{"color": "#15803D", "value": None}, {"color": "#B91C1C", "value": 1}],
                description="Active anomaly alerts from Model 3 fault detection.",
            ),
            section_row(8, "Power & Temperature Trends", y=8),
            area_chart(
                9,
                "Live Facility Power (kW)",
                "IT load vs. cooling demand vs. total power over time.",
                f"SELECT ts AS time, "
                f"logics_tot_kw AS \"Total Power\", "
                f"logics_tot_ict_kw AS \"IT Servers\", "
                f"logics_cooling_power_kw AS \"Cooling System\" "
                f"FROM public.facility_telemetry WHERE {FAC_FILTER} AND $__timeFilter(ts) ORDER BY ts;",
                x=0, y=9, w=12, h=8, unit="kw", fill=14,
                overrides=[
                    col_color("Total Power", C_PURPLE, width=2),
                    col_color("IT Servers", C_BLUE),
                    col_color("Cooling System", C_AMBER),
                ],
            ),
            area_chart(
                10,
                "Air Loop & Outdoor Temperature (°C)",
                "Ambient outdoor weather compared to CRAC supply and return air temperatures.",
                f"SELECT c.ts AS time, "
                f"AVG(c.vertiv_return_air_temperature) AS \"CRAC Return Air\", "
                f"AVG(c.vertiv_supply_air_temperature) AS \"CRAC Supply Air\", "
                f"AVG(w.weather_temp_c) AS \"Outdoor Weather\" "
                f"FROM public.cooling_unit_telemetry c "
                f"LEFT JOIN public.site_weather_telemetry w ON w.ts = c.ts "
                f"WHERE {FAC_FILTER.replace('scenario_id', 'c.scenario_id')} AND $__timeFilter(c.ts) "
                f"GROUP BY c.ts ORDER BY c.ts;",
                x=12, y=9, w=12, h=8, unit="celsius", fill=12,
                overrides=[
                    col_color("CRAC Return Air", C_AMBER),
                    col_color("CRAC Supply Air", C_TEAL),
                    col_color("Outdoor Weather", C_BLUE, dash=[6, 4]),
                ],
            ),
            section_row(11, "Rack Temperatures & Cooling Units (CRACs)", y=17),
            bar_gauge_panel(
                12,
                "Peak Intake Temperature by Rack (ASHRAE TC 9.9)",
                "Green ≤ 27 °C (Recommended) · Amber 27–32 °C (Warm) · Red ≥ 32 °C (Class A1 Max).",
                f"SELECT 'Rack ' || rack_id AS metric, ROUND(MAX(ipmi_ambient)::numeric, 1) AS value "
                f"FROM public.server_telemetry "
                f"WHERE ts = (SELECT MAX(ts) FROM public.server_telemetry WHERE {FAC_FILTER}) AND {FAC_FILTER} "
                f"GROUP BY rack_id ORDER BY rack_id;",
                x=0, y=18, w=9, h=7, unit="celsius", min_val=15, max_val=34,
                steps=[{"color": C_GREEN, "value": None}, {"color": C_AMBER, "value": 27}, {"color": C_RED, "value": 32}],
            ),
            table_panel(
                13,
                "Cooling Units Status (cdz1 – cdz6)",
                "Current live readings across all 6 Vertiv CRAC units. Free cooling hardware exists only on cdz1–cdz4.",
                f"SELECT UPPER(unit_id) AS \"Unit\", "
                f"ROUND(vertiv_supply_air_temperature::numeric, 1) AS \"Supply (°C)\", "
                f"ROUND(vertiv_return_air_temperature::numeric, 1) AS \"Return (°C)\", "
                f"ROUND(vertiv_fan_speed::numeric, 1) AS \"Fan\", "
                f"ROUND(vertiv_compressor_utilization::numeric, 1) AS \"Compressor\", "
                f"CASE WHEN unit_id IN ('cdz5','cdz6') THEN 'NO_HW' "
                f"     WHEN vertiv_free_cooling_status > 0.05 THEN 'ON' ELSE 'OFF' END AS \"Free Cooling\" "
                f"FROM public.cooling_unit_telemetry "
                f"WHERE ts = (SELECT MAX(ts) FROM public.cooling_unit_telemetry WHERE {FAC_FILTER}) "
                f"ORDER BY unit_id;",
                x=9, y=18, w=15, h=7,
                overrides=[
                    gauge_col("Fan", "percent", 100, [{"color": C_RED, "value": None}, {"color": C_BLUE, "value": 60}]),
                    gauge_col("Compressor", "percent", 100, [{"color": C_GREEN, "value": None}, {"color": C_AMBER, "value": 35}, {"color": C_RED, "value": 75}]),
                    pill_col("Free Cooling", {
                        "ON": {"color": "#15803D", "text": "ON"},
                        "OFF": {"color": "#475569", "text": "OFF"},
                        "NO_HW": {"color": "#334155", "text": "N/A (No HW)"},
                    }),
                ],
            ),
        ],
    }


# ==============================================================================
# PAGE 2: AI Predictions & Decisions (Dedicated 3-Model Intelligence View)
# ==============================================================================
def build_ai_intelligence() -> dict:
    return {
        "uid": "see-dc-ai-v1",
        "title": "SEE DC — AI Predictions & Decisions",
        "tags": ["see-dc", "ai", "predictions", "optimization"],
        "timezone": "browser",
        "style": "dark",
        "time": {"from": "2026-11-30T23:00:00Z", "to": "2026-12-08T01:00:00Z"},
        "refresh": "30s",
        "schemaVersion": 39,
        "version": 1,
        "editable": True,
        "templating": {"list": [scenario_var("sim_1w_demo_001")]},
        "panels": [
            top_nav(1, "ai"),
            section_row(2, "AI Impact Summary", y=3),
            kpi_card(
                3, "Cooling Energy Saved",
                f"SELECT COALESCE(SUM(saved_cooling_kwh), 0) AS value FROM public.rl_decisions WHERE {SCEN_FILTER};",
                x=0, y=4, w=5, unit="kwatth", decimals=2, color_mode="background_solid", graph_mode="none",
                steps=[{"color": "#15803D", "value": None}],
                description="Simulated cooling-plant energy saved by Split RL (16+2) vs. baseline.",
            ),
            kpi_card(
                4, "Cooling Energy Reduction",
                f"SELECT CASE WHEN SUM(baseline_cooling_kwh) > 0 THEN 100.0 * SUM(saved_cooling_kwh) / SUM(baseline_cooling_kwh) ELSE 0 END AS value FROM public.rl_decisions WHERE {SCEN_FILTER};",
                x=5, y=4, w=5, unit="percent", decimals=2, color_mode="background_solid", graph_mode="none",
                steps=[{"color": "#0F766E", "value": None}],
                description="Cooling-plant percentage saving (simulated, same IT load & weather).",
            ),
            kpi_card(
                5, "Peak Temp Forecast",
                f"SELECT MAX(pred_temp_c) AS value FROM public.v_grafana_latest_hotspots WHERE {SCEN_FILTER};",
                x=10, y=4, w=5, unit="celsius", decimals=1, color_mode="value", graph_mode="none",
                steps=[{"color": C_GREEN, "value": None}, {"color": C_AMBER, "value": 27}, {"color": C_RED, "value": 32}],
                description="Highest server intake temperature predicted by Model 1 (+15/+60 min).",
            ),
            kpi_card(
                6, "Servers > 27 °C (Forecast)",
                f"SELECT COUNT(DISTINCT server_id) AS value FROM public.v_grafana_latest_hotspots WHERE {SCEN_FILTER} AND pred_temp_c >= 27.0;",
                x=15, y=4, w=5, unit="none", decimals=0, color_mode="value", graph_mode="none",
                steps=[{"color": C_GREEN, "value": None}, {"color": C_AMBER, "value": 1}, {"color": C_RED, "value": 10}],
                description="Above ASHRAE TC 9.9 Recommended (27 °C), not necessarily above A1 limit (32 °C).",
            ),
            kpi_card(
                7, "Fault Alerts Detected",
                f"SELECT COUNT(*) AS value FROM public.v_grafana_active_anomalies WHERE {SCEN_FILTER};",
                x=20, y=4, w=4, unit="none", decimals=0, color_mode="background_solid", graph_mode="none",
                steps=[{"color": "#15803D", "value": None}, {"color": "#B91C1C", "value": 1}],
                description="Abnormal server or cooling-plant behavior caught by Model 3.",
            ),
            section_row(8, "1. Cooling Optimizer — AI Decisions vs. Current Operation (Split RL)", y=8),
            area_chart(
                9,
                "Cooling Power: Baseline vs. AI Cooling Optimizer (Simulated, kW)",
                "The gap between the dashed baseline and green AI curve is the simulated cooling energy saved.",
                f"SELECT ts AS time, "
                f"baseline_p_cool_kw AS \"Current Operation (Baseline)\", "
                f"optimized_p_cool_kw AS \"AI Cooling Optimizer (Split RL)\" "
                f"FROM public.rl_decisions WHERE {SCEN_FILTER} AND $__timeFilter(ts) ORDER BY ts;",
                x=0, y=9, w=14, h=8, unit="kw", fill=18,
                overrides=[
                    col_color("Current Operation (Baseline)", C_SLATE, dash=[8, 5]),
                    col_color("AI Cooling Optimizer (Split RL)", C_GREEN, width=3),
                ],
                no_value="Select 'sim_1w_demo_001' or 'All Data' to view AI optimization curves.",
            ),
            area_chart(
                10,
                "Recommended Chilled-Water Supply Temp (°C)",
                "Raising CHW supply temperature slightly improves chiller efficiency while keeping racks safe.",
                f"SELECT ts AS time, "
                f"(chw_decisions->>'chw_supply_temp_c')::double precision AS \"CHW Supply Target (°C)\" "
                f"FROM public.rl_decisions WHERE {SCEN_FILTER} AND $__timeFilter(ts) ORDER BY ts;",
                x=14, y=9, w=10, h=8, unit="celsius", fill=20, ymin=14, ymax=22,
                overrides=[col_color("CHW Supply Target (°C)", C_BLUE, width=2)],
            ),
            table_panel(
                11,
                "Latest AI Recommended Settings per Cooling Unit (cdz1 – cdz6)",
                "Split RL controls each CRAC independently (decision-support only — never sent to real hardware). Free cooling exists only on cdz1–cdz4.",
                f"WITH latest AS (SELECT crac_decisions FROM public.rl_decisions WHERE {SCEN_FILTER} ORDER BY ts DESC LIMIT 1) "
                f"SELECT UPPER(kv.key) AS \"Cooling Unit\", "
                f"ROUND((kv.value->>'fan_speed_pct')::numeric, 1) AS \"Fan Speed\", "
                f"ROUND((kv.value->>'compressor_pct')::numeric, 1) AS \"Compressor\", "
                f"CASE WHEN kv.key IN ('cdz5','cdz6') THEN 'NO_HW' "
                f"     WHEN (kv.value->>'free_cooling_status')::double precision > 0.05 THEN 'ACTIVE' ELSE 'OFF' END AS \"Free Cooling\" "
                f"FROM latest, jsonb_each(latest.crac_decisions) AS kv(key, value) "
                f"ORDER BY kv.key;",
                x=0, y=17, w=14, h=7,
                overrides=[
                    gauge_col("Fan Speed", "percent", 100, [{"color": C_RED, "value": None}, {"color": C_BLUE, "value": 60}]),
                    gauge_col("Compressor", "percent", 100, [{"color": C_GREEN, "value": None}, {"color": C_AMBER, "value": 30}, {"color": C_RED, "value": 70}]),
                    pill_col("Free Cooling", {
                        "ACTIVE": {"color": "#15803D", "text": "ACTIVE"},
                        "OFF": {"color": "#475569", "text": "OFF"},
                        "NO_HW": {"color": "#334155", "text": "N/A (No HW)"},
                    }),
                ],
                no_value="No AI recommendations yet for this selection.",
            ),
            kpi_card(
                12, "Recommended CHW Supply",
                f"SELECT (chw_decisions->>'chw_supply_temp_c')::double precision AS value FROM public.rl_decisions WHERE {SCEN_FILTER} ORDER BY ts DESC LIMIT 1;",
                x=14, y=17, w=5, h=7, unit="celsius", decimals=2, color_mode="value", graph_mode="area",
                steps=[{"color": C_BLUE, "value": None}, {"color": C_TEAL, "value": 17}],
                description="Shared chilled-water supply temperature target.",
            ),
            kpi_card(
                13, "Recommended CHW Flow",
                f"SELECT (chw_decisions->>'chw_flow_raw')::double precision AS value FROM public.rl_decisions WHERE {SCEN_FILTER} ORDER BY ts DESC LIMIT 1;",
                x=19, y=17, w=5, h=7, unit="none", decimals=0, color_mode="value", graph_mode="area",
                steps=[{"color": C_INDIGO, "value": None}],
                description="Shared chilled-water flow command (raw sensor units).",
            ),
            section_row(14, "2. Thermal Forecast (Model 1)  &  3. Fault Detection (Model 3)", y=24),
            area_chart(
                15,
                "Predicted Rack Temperatures vs. ASHRAE TC 9.9 (°C)",
                "Amber line = 27 °C Recommended Upper | Red line = 32 °C Class A1 Allowable Max.",
                f"SELECT ts AS time, "
                f"pred_next_t_rack_max_c AS \"Warmest Rack (Peak)\", "
                f"pred_next_t_rack_avg_c AS \"Average Rack\" "
                f"FROM public.rl_decisions WHERE {SCEN_FILTER} AND $__timeFilter(ts) ORDER BY ts;",
                x=0, y=25, w=12, h=8, unit="celsius", ymin=16, ymax=34, fill=14,
                thresh_mode="line",
                thresh_steps=[
                    {"color": "transparent", "value": None},
                    {"color": C_AMBER, "value": 27},
                    {"color": C_RED, "value": 32},
                ],
                overrides=[
                    col_color("Warmest Rack (Peak)", C_AMBER, width=2),
                    col_color("Average Rack", C_BLUE),
                ],
            ),
            table_panel(
                16,
                "Warmest Forecasted Servers (+15 & +60 Min)",
                "Model 1 LightGBM forecast ranked hottest-first. Optimal < 27 °C · Warm 27–30 °C · Critical ≥ 30 °C.",
                f"SELECT 'Rack ' || rack_id AS \"Rack\", server_id AS \"Server\", "
                f"horizon_min || ' min' AS \"Ahead\", "
                f"ROUND(current_temp_c::numeric, 1) AS \"Now (°C)\", "
                f"ROUND(pred_temp_c::numeric, 1) AS \"Forecast (°C)\", "
                f"severity AS \"Status\" "
                f"FROM public.v_grafana_latest_hotspots WHERE {SCEN_FILTER} "
                f"ORDER BY pred_temp_c DESC LIMIT 10;",
                x=12, y=25, w=12, h=8,
                overrides=[
                    pill_col("Status", {
                        "NORMAL": {"color": "#15803D", "text": "Optimal"},
                        "WARN": {"color": "#B45309", "text": "Warm (>27°C)"},
                        "CRIT": {"color": "#B91C1C", "text": "Critical (≥30°C)"},
                    }),
                ],
            ),
            table_panel(
                17,
                "Fault & Anomaly Detection Alerts (Model 3)",
                "Monitors both individual servers (PCA Ensemble) and total cooling plant efficiency (CatBoost).",
                f"SELECT ts AS \"Time\", affected_entity AS \"Equipment\", "
                f"ROUND(anomaly_score::numeric, 2) AS \"Score\", "
                f"severity AS \"Severity\", explanation AS \"What Happened\" "
                f"FROM public.v_grafana_active_anomalies WHERE {SCEN_FILTER} ORDER BY ts DESC LIMIT 15;",
                x=0, y=33, w=24, h=6,
                no_value="All systems healthy — no unusual server or cooling behavior detected in this period.",
            ),
        ],
    }


# ==============================================================================
# PAGE 3: History & Energy Reports (All Data, Legacy 2021 & Scenario Rollups)
# ==============================================================================
def build_history_reports() -> dict:
    return {
        "uid": "see-dc-hist-v1",
        "title": "SEE DC — History & Energy Reports",
        "tags": ["see-dc", "history", "energy", "reports"],
        "timezone": "browser",
        "style": "dark",
        "time": {"from": "2021-01-01T00:00:00Z", "to": "2027-01-01T00:00:00Z"},
        "refresh": "",
        "schemaVersion": 39,
        "version": 3,
        "editable": True,
        "templating": {"list": [scenario_var("ALL")]},
        "panels": [
            top_nav(1, "hist"),
            section_row(2, "Energy Totals (Selected Dataset / Time Period)", y=3),
            kpi_card(
                3, "Total Readings",
                f"SELECT COUNT(*) AS value FROM public.facility_telemetry WHERE {FAC_FILTER};",
                x=0, y=4, w=4, unit="none", decimals=0, color_mode="value", graph_mode="none",
                steps=[{"color": C_BLUE, "value": None}],
                description="5-minute telemetry snapshots matching current filter.",
            ),
            kpi_card(
                4, "Baseline Cooling (Sim)",
                f"SELECT COALESCE(SUM(baseline_cooling_kwh), 0) AS value FROM public.rl_decisions WHERE {SCEN_FILTER};",
                x=4, y=4, w=5, unit="kwatth", decimals=2, color_mode="value", graph_mode="none",
                steps=[{"color": C_SLATE, "value": None}],
            ),
            kpi_card(
                5, "AI-Optimized Cooling (Sim)",
                f"SELECT COALESCE(SUM(optimized_cooling_kwh), 0) AS value FROM public.rl_decisions WHERE {SCEN_FILTER};",
                x=9, y=4, w=5, unit="kwatth", decimals=2, color_mode="value", graph_mode="none",
                steps=[{"color": C_TEAL, "value": None}],
            ),
            kpi_card(
                6, "Energy Saved (Sim)",
                f"SELECT COALESCE(SUM(saved_cooling_kwh), 0) AS value FROM public.rl_decisions WHERE {SCEN_FILTER};",
                x=14, y=4, w=5, unit="kwatth", decimals=2, color_mode="background_solid", graph_mode="none",
                steps=[{"color": "#15803D", "value": None}],
            ),
            kpi_card(
                7, "Saving Percentage",
                f"SELECT CASE WHEN SUM(baseline_cooling_kwh) > 0 THEN 100.0 * SUM(saved_cooling_kwh) / SUM(baseline_cooling_kwh) ELSE 0 END AS value FROM public.rl_decisions WHERE {SCEN_FILTER};",
                x=19, y=4, w=5, unit="percent", decimals=2, color_mode="background_solid", graph_mode="none",
                steps=[{"color": "#0F766E", "value": None}],
                description="Cooling-plant saving only (not whole data-center energy).",
            ),
            section_row(8, "Historical Power & Daily Energy Comparison", y=8),
            area_chart(
                9,
                "Historical Facility Power (IT, Cooling & Total, kW)",
                "Combines real Sep 2021 Marconi100 telemetry and Dec 2026 simulated scenarios seamlessly.",
                f"SELECT ts AS time, "
                f"logics_tot_kw AS \"Total Power\", "
                f"logics_tot_ict_kw AS \"IT Servers\", "
                f"logics_cooling_power_kw AS \"Cooling Plant\" "
                f"FROM public.facility_telemetry WHERE {FAC_FILTER} AND $__timeFilter(ts) ORDER BY ts;",
                x=0, y=9, w=14, h=8, unit="kw", fill=12,
                overrides=[
                    col_color("Total Power", C_PURPLE),
                    col_color("IT Servers", C_BLUE),
                    col_color("Cooling Plant", C_AMBER),
                ],
            ),
            {
                "id": 10,
                "type": "barchart",
                "title": "Daily Cooling Energy: Baseline vs. AI Optimizer (kWh)",
                "description": "Comparison per day (simulated cooling-plant energy).",
                "datasource": DS,
                "gridPos": {"x": 14, "y": 9, "w": 10, "h": 8},
                "fieldConfig": {
                    "defaults": {"unit": "kwatth", "decimals": 1, "noValue": "Click 'All Data' or 'Dec 2026 7-Day Demo' above to view AI energy bars."},
                    "overrides": [
                        col_color("Baseline (kWh)", C_SLATE),
                        col_color("AI Optimizer (kWh)", C_GREEN),
                        col_color("Saved (kWh)", C_BLUE),
                    ],
                },
                "options": {"orientation": "auto", "legend": {"displayMode": "list", "placement": "bottom"}, "showValue": "auto"},
                "targets": [pg_target(
                    f"SELECT to_char(day, 'YYYY-MM-DD') AS \"Day\", "
                    f"ROUND(baseline_cooling_kwh::numeric, 1) AS \"Baseline (kWh)\", "
                    f"ROUND(optimized_cooling_kwh::numeric, 1) AS \"AI Optimizer (kWh)\", "
                    f"ROUND(saved_cooling_kwh::numeric, 1) AS \"Saved (kWh)\" "
                    f"FROM public.v_grafana_daily_energy WHERE {SCEN_FILTER} ORDER BY day;",
                    fmt="table",
                )],
            },
            section_row(11, "Where Cooling Energy Goes (Estimated Component Share)", y=17),
            area_chart(
                12,
                "Cooling Power Breakdown (Estimated, kW — Not Per-CRAC Metered)",
                "Model-estimated split across chiller, CHW pumps, DX compressors, and CRAC fans.",
                f"SELECT ts AS time, "
                f"sim_p_chiller_kw_est AS \"Chiller\", "
                f"sim_p_pump_kw_est AS \"CHW Pumps\", "
                f"sim_p_comp_kw_est AS \"DX Compressors\", "
                f"sim_p_fan_kw_est AS \"CRAC Fans\" "
                f"FROM public.rl_decisions WHERE {SCEN_FILTER} AND $__timeFilter(ts) ORDER BY ts;",
                x=0, y=18, w=24, h=8, unit="kw", fill=68, stack="normal",
                overrides=[
                    col_color("Chiller", C_INDIGO),
                    col_color("CHW Pumps", C_BLUE),
                    col_color("DX Compressors", C_AMBER),
                    col_color("CRAC Fans", C_GREEN),
                ],
                no_value="Only available for simulated AI optimization runs (click 'Dec 2026 7-Day Demo' above).",
            ),
            section_row(13, "Completed Run Summaries", y=26),
            table_panel(
                14,
                "All Processed Runs & Energy Results",
                "High-level rollup for every scenario stored in Supabase.",
                "SELECT scenario_id AS \"Run / Scenario\", "
                "total_ticks_processed AS \"Readings\", "
                "ROUND(duration_hours::numeric, 1) AS \"Duration (h)\", "
                "ROUND(baseline_cooling_kwh::numeric, 2) AS \"Baseline (kWh)\", "
                "ROUND(optimized_cooling_kwh::numeric, 2) AS \"AI Optimizer (kWh)\", "
                "ROUND(total_saved_kwh::numeric, 2) AS \"Saved (kWh)\", "
                "ROUND(total_saving_pct::numeric, 2) AS \"Saved (%)\", "
                "thermal_violations AS \"Violations (>30°C)\", "
                "processing_status AS \"Status\" "
                "FROM public.scenario_summaries ORDER BY updated_at DESC;",
                x=0, y=27, w=24, h=6,
                overrides=[
                    {"matcher": {"id": "byName", "options": "Saved (%)"}, "properties": [
                        {"id": "unit", "value": "percent"},
                        {"id": "custom.cellOptions", "value": {"type": "color-background", "mode": "basic"}},
                        {"id": "thresholds", "value": {"mode": "absolute", "steps": [{"color": "#15803D", "value": None}]}},
                    ]},
                    pill_col("Status", {
                        "completed": {"color": "#15803D", "text": "Completed"},
                        "processing": {"color": "#1D4ED8", "text": "Processing"},
                        "failed": {"color": "#B91C1C", "text": "Failed"},
                    }),
                ],
            ),
        ],
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    outputs = [
        ("see_dc_live_monitoring.json", build_realtime_monitor()),
        ("see_dc_ai_intelligence.json", build_ai_intelligence()),
        ("see_dc_historical_scenarios.json", build_history_reports()),
    ]
    for fname, obj in outputs:
        p = OUT_DIR / fname
        p.write_text(json.dumps(obj, indent=2), encoding="utf-8")
        print(f"Wrote {p.name} ({len(obj['panels'])} panels) -> uid={obj['uid']}")


if __name__ == "__main__":
    main()
