"""Core unit & hardware-constraint tests for SEE DC Integrated Digital Twin Platform."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from backend.mqtt_subscriber import parse_tick
from models.split_rl_optimization.energy_accounting import EnergyAccumulator
from scenario_generator.generator import generate_one_week_scenario


def test_scenario_generator_enforces_hardware_constraints(tmp_path: Path) -> None:
    out_path, meta = generate_one_week_scenario(
        scenario_id="pytest_1d", n_days=1, seed=7, out_dir=tmp_path
    )
    assert out_path.exists()
    assert meta["n_ticks"] == 288
    assert meta["is_simulated"] is True

    with out_path.open("r", encoding="utf-8") as f:
        lines = [json.loads(line) for line in f if line.strip()]
    assert len(lines) == 288

    for tick in lines:
        assert tick["scenario_id"] == "pytest_1d"
        assert tick["is_simulated"] is True
        assert tick["source"] == "SIMULATED"
        assert len(tick["cooling_units"]) == 6
        assert len(tick["servers"]) == 120
        for u in tick["cooling_units"]:
            assert u["vertiv_Fan_Speed"] >= 60.0
            if u["unit_id"] in {"cdz5", "cdz6"}:
                assert u["vertiv_Free_Cooling_Status"] == 0.0

        # Ensure MQTT subscriber parses every tick cleanly without error
        sc_id, is_sim, fac_row, w_row, cracs, chillers, srvs = parse_tick(tick)
        assert sc_id == "pytest_1d"
        assert is_sim is True
        assert len(cracs) == 6
        assert len(chillers) == 1
        assert len(srvs) == 120


def test_energy_accounting_exact_formula() -> None:
    acc = EnergyAccumulator(dt_hours=5.0 / 60.0)
    for _ in range(12):  # 1 hour
        acc.add_step("2026-12-01", baseline_p_cool_kw=300.0, optimized_p_cool_kw=282.0, it_kw=800.0)
    s = acc.summary()
    assert np.isclose(s["baseline_cooling_kwh"], 300.0)
    assert np.isclose(s["optimized_cooling_kwh"], 282.0)
    assert np.isclose(s["total_saved_kwh"], 18.0)
    assert np.isclose(s["total_saving_pct"], 6.0)
    # Whole DC saving must NOT equal cooling-only saving %!
    assert np.isclose(s["whole_dc_saving_pct"], round(100.0 * 18.0 / 1100.0, 2))


def test_exact_gateway_tick_schema_without_scenario_id() -> None:
    """Verify exact dc/gateway/tick format (20 servers, no scenario_id/is_simulated)."""
    sample_path = Path(__file__).resolve().parent.parent.parent / "iot_db" / "sample_gateway_tick.json"
    tick = json.loads(sample_path.read_text(encoding="utf-8"))
    sc_id, is_sim, fac_row, w_row, cracs, chillers, srvs = parse_tick(tick)
    assert sc_id == "historical_replay_live"
    assert is_sim is False
    assert fac_row[1] == "historical_replay"
    assert w_row is not None
    assert len(cracs) == 6
    assert len(chillers) == 1
    assert len(srvs) == 20

