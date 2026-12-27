"""Split CRAC + Chiller RL (16+2 Actions) Integration Adapter.

Strictly reuses WITHOUT modifying:
  - physics_sim_rl/results_v2/crac_chiller_level/pol_crac_only_16.npz    (16 CRAC actions)
  - physics_sim_rl/results_v2/crac_chiller_level/pol_chiller_only_2.npz  (2 shared CHW actions)
  - physics_sim_rl/results_v2/physics_params_v2.json                     (v2 5-Phase Simulator)
  - physics_sim_rl/safety_shield.py                                      (Independent Safety Shield)
  - physics_sim_rl/config.py / controllers.py / simulator.py

Hardware-grounded constraints (ZERO extrapolation below observed telemetry):
  - Fan speed >= 60.0% on all 6 CRAC units
  - Free cooling allowed ONLY on cdz1..cdz4; ALWAYS 0.0 on cdz5 & cdz6 (hall max = 4/6 = 0.667)
  - Weather gate: free cooling forced to 0 when T_out > min(18.0 C, T_chw_sup - 1.0 C)

SIMULATION / DECISION-SUPPORT ONLY — NEVER issues real BMS write commands!
"""

from __future__ import annotations

import importlib.util
import json
import sys
import types
from pathlib import Path
from typing import Any

import numpy as np

from config.settings import CRAC_IDS, RACK_IDS, STEP_HOURS, get_paths

POLICY_VERSION = "split_crac_chiller_16_2_grounded_v1"

# Exact 18-action bounds matching crac_chiller_level_benchmark.py
PU_LO = np.array([60.0] * 6 + [0.0] * 6 + [0.0] * 4 + [15.0, 2000.0], dtype=np.float64)
PU_HI = np.array([100.0] * 6 + [100.0] * 6 + [1.0] * 4 + [22.0, 7000.0], dtype=np.float64)


def _import_physics_modules(phys_dir: Path):
    """Safely load physics_sim_rl modules without colliding with SEE_DC_Platform/config package."""
    phys_str = str(phys_dir)
    saved_config = sys.modules.get("config")
    # Save any platform submodules under config.*
    saved_config_sub = {k: v for k, v in sys.modules.items() if k.startswith("config.")}
    try:
        spec = importlib.util.spec_from_file_location("config", phys_dir / "config.py")
        assert spec is not None and spec.loader is not None
        phys_cfg = importlib.util.module_from_spec(spec)
        sys.modules["config"] = phys_cfg
        spec.loader.exec_module(phys_cfg)

        if phys_str not in sys.path:
            sys.path.insert(0, phys_str)

        import controllers as phys_controllers  # type: ignore
        import safety_shield as phys_shield  # type: ignore
        import simulator as phys_sim  # type: ignore

        return phys_cfg, phys_controllers, phys_shield, phys_sim
    finally:
        # Restore SEE_DC_Platform's `config` package cleanly so the rest of the platform works normally
        if saved_config is not None:
            sys.modules["config"] = saved_config
        else:
            sys.modules.pop("config", None)
        sys.modules.update(saved_config_sub)


class SplitCRACChillerRL:
    """Wrapper maintaining separate CRAC (16-act) and Chiller (2-act) policy networks."""

    def __init__(self) -> None:
        paths = get_paths()
        phys_cfg, phys_controllers, phys_shield, phys_sim = _import_physics_modules(paths["physics_sim_dir"])

        HardLimits = phys_cfg.HardLimits
        PolicyMLP = phys_controllers.PolicyMLP
        build_rich_obs = phys_controllers.build_rich_obs
        SafetyShield = phys_shield.SafetyShield
        check_step_violations = phys_shield.check_step_violations
        DataCenterPhysicsSimulator = phys_sim.DataCenterPhysicsSimulator
        SimState = phys_sim.SimState

        self._build_rich_obs = build_rich_obs
        self._check_viols = check_step_violations
        self._SimState = SimState

        self.limits = HardLimits(
            fan_min_pct=60.0,
            fan_max_pct=100.0,
            comp_min_pct=0.0,
            comp_max_pct=100.0,
            fc_min=0.0,
            fc_max=4.0 / 6.0,
            chw_sup_min_c=15.0,
            chw_sup_max_c=22.0,
            chw_flow_min_raw=2000.0,
            chw_flow_max_raw=7000.0,
            fc_max_outdoor_c=18.0,
            fc_min_approach_c=1.0,
            max_delta_fan_pct=6.0,
            max_delta_comp_pct=10.0,
            max_delta_fc=0.25,
            max_delta_chw_sup_c=0.50,
            max_delta_chw_flow=400.0,
        )
        self.sim = DataCenterPhysicsSimulator.load(paths["physics_params_v2"])
        self.shield = SafetyShield(self.sim, limits=self.limits, temp_margin_c=0.25, lookahead_steps=3)

        # Load the exact two independent policies (16 CRAC + 2 Chiller)
        d_c = np.load(paths["split_crac_weights"])
        self.crac_policy = PolicyMLP(d_c["W1"].shape[0], d_c["W1"].shape[1], d_c["W3"].shape[1], seed=0)
        self.crac_policy.load(paths["split_crac_weights"])

        d_h = np.load(paths["split_chiller_weights"])
        self.chiller_policy = PolicyMLP(d_h["W1"].shape[0], d_h["W1"].shape[1], d_h["W3"].shape[1], seed=0)
        self.chiller_policy.load(paths["split_chiller_weights"])

        self.opt_state = None
        self.base_state = None
        self.prev_opt_ctrl = None

    @staticmethod
    def _pu_to_hall(u18: np.ndarray) -> np.ndarray:
        return np.array([
            float(np.mean(u18[0:6])),
            float(np.mean(u18[6:12])),
            float(np.sum(u18[12:16]) / 6.0),  # cdz5 & cdz6 always 0.0!
            float(u18[16]),
            float(u18[17]),
        ], dtype=np.float64)

    @staticmethod
    def _format_u18(u18: np.ndarray) -> dict[str, Any]:
        return {
            "crac_units": {
                uid: {
                    "fan_speed_pct": round(float(u18[i]), 2),
                    "compressor_pct": round(float(u18[6 + i]), 2),
                    "free_cooling_status": round(float(u18[12 + i]), 3) if i < 4 else 0.0,
                }
                for i, uid in enumerate(CRAC_IDS)
            },
            "chiller_chw": {
                "chw_supply_temp_c": round(float(u18[16]), 2),
                "chw_flow_raw": round(float(u18[17]), 1),
            },
        }

    def reset_states(self, init_row: dict[str, Any]) -> None:
        """Initialize both baseline & optimized simulator states ONCE from identical initial readings."""
        s = self._SimState(
            t_rack_avg_c=np.asarray(init_row["rack_avg_c"], dtype=np.float64),
            t_rack_max_c=np.asarray(init_row["rack_max_c"], dtype=np.float64),
            t_rack_gpu_c=np.asarray(init_row["rack_gpu_c"], dtype=np.float64),
            t_sup_c=float(init_row["t_sup_c"]),
            t_ret_c=float(init_row["t_ret_c"]),
            t_chw_ret_c=float(init_row["t_chw_ret_c"]),
        )
        self.opt_state = s.copy()
        self.base_state = s.copy()
        lo, hi = self.limits.action_lo(), self.limits.action_hi()
        p = np.clip(np.asarray(init_row["hist_ctrl_5"], dtype=np.float64), lo, hi)
        if init_row["t_out_c"] > self.limits.fc_max_outdoor_c or init_row["t_out_c"] > p[3] - self.limits.fc_min_approach_c:
            p[2] = 0.0
        self.prev_opt_ctrl = p

    def step(self, tick_ctx: dict[str, Any], scenario_id: str) -> tuple[tuple[Any, ...], dict[str, float]]:
        """Run ONE closed-loop 5-min step returning DB row for `rl_decisions` + energy info."""
        assert self.opt_state is not None and self.base_state is not None and self.prev_opt_ctrl is not None
        p_rack = np.asarray(tick_ctx["rack_power_kw"], dtype=np.float64)
        p_it = float(tick_ctx["p_it_kw"])
        t_out = float(tick_ctx["t_out_c"])
        rh = float(tick_ctx["rh_pct"])
        tod_s = float(tick_ctx["tod_sin"])
        tod_c = float(tick_ctx["tod_cos"])
        hist_ctrl = np.asarray(tick_ctx["hist_ctrl_5"], dtype=np.float64)

        obs = self._build_rich_obs(self.opt_state, self.prev_opt_ctrl, p_it, p_rack, t_out, rh, tod_s, tod_c, 1.0)

        # Separate independent inference: CRAC (16 actions) + Chiller (2 actions)
        a_crac = np.clip(self.crac_policy.forward(obs), -1.0, 1.0)
        a_chw = np.clip(self.chiller_policy.forward(obs), -1.0, 1.0)
        u16_req = PU_LO[:16] + 0.5 * (a_crac + 1.0) * (PU_HI[:16] - PU_LO[:16])
        u2_req = PU_LO[16:18] + 0.5 * (a_chw + 1.0) * (PU_HI[16:18] - PU_LO[16:18])
        u18_req = np.concatenate([u16_req, u2_req])
        hall_req = self._pu_to_hall(u18_req)

        # Safety shield validates & clamps hall-equivalent command
        dec = self.shield.filter(hall_req, self.prev_opt_ctrl, self.opt_state, p_rack, p_it, t_out, 1.0)
        hall_exec = dec.safe_action

        # Map executed safe adjustment cleanly back onto 18 per-unit/CHW actions (fc_5..6 ALWAYS 0!)
        u18_exec = u18_req.copy()
        u18_exec[0:6] = np.clip(u18_exec[0:6] + (hall_exec[0] - float(np.mean(u18_exec[0:6]))), 60.0, 100.0)
        u18_exec[6:12] = np.clip(u18_exec[6:12] + (hall_exec[1] - float(np.mean(u18_exec[6:12]))), 0.0, 100.0)
        if t_out > self.limits.fc_max_outdoor_c or t_out > hall_exec[3] - self.limits.fc_min_approach_c:
            u18_exec[12:16] = 0.0
        elif float(np.sum(u18_exec[12:16]) / 6.0) > 1e-6:
            scale = hall_exec[2] / float(np.sum(u18_exec[12:16]) / 6.0)
            u18_exec[12:16] = np.clip(u18_exec[12:16] * scale, 0.0, 1.0)
        u18_exec[16:18] = hall_exec[3:5]

        # Advance BOTH baseline (historical actions) and optimized (Split RL 16+2) on IDENTICAL physics!
        base_out = self.sim.step(self.base_state, p_rack, p_it, hist_ctrl, t_out, 1.0)
        opt_out = self.sim.step(self.opt_state, p_rack, p_it, hall_exec, t_out, 1.0)

        viols = self._check_viols(opt_out.state, hall_exec, self.prev_opt_ctrl, t_out, self.limits)
        n_therm = sum(1 for v in viols if v["constraint"] in ("rack_max_temp", "rack_avg_temp", "gpu_max_temp", "supply_air_high", "supply_air_low"))

        b_kwh = float(base_out.p_cool_total_kw) * STEP_HOURS
        o_kwh = float(opt_out.p_cool_total_kw) * STEP_HOURS
        s_kwh = b_kwh - o_kwh
        step_pct = (100.0 * s_kwh / b_kwh) if b_kwh > 0 else 0.0

        req_fmt = self._format_u18(u18_req)
        exec_fmt = self._format_u18(u18_exec)
        state_summary = {
            "t_rack_max_worst_c": round(float(self.opt_state.t_rack_max_c.max()), 3),
            "t_rack_avg_mean_c": round(float(self.opt_state.t_rack_avg_c.mean()), 3),
            "t_sup_c": round(float(self.opt_state.t_sup_c), 3),
            "t_ret_c": round(float(self.opt_state.t_ret_c), 3),
            "t_out_c": round(t_out, 3),
            "p_it_kw": round(p_it, 2),
        }
        pred_racks = {
            f"rack_{rid}": {
                "avg_c": round(float(opt_out.state.t_rack_avg_c[i]), 3),
                "max_c": round(float(opt_out.state.t_rack_max_c[i]), 3),
                "gpu_max_c": round(float(opt_out.state.t_rack_gpu_c[i]), 3),
            }
            for i, rid in enumerate(RACK_IDS)
        }

        row = (
            scenario_id,
            tick_ctx["ts"],
            json.dumps(state_summary),
            json.dumps(req_fmt),
            json.dumps(exec_fmt),
            json.dumps(exec_fmt["crac_units"]),
            json.dumps(exec_fmt["chiller_chw"]),
            bool(dec.intervened),
            "|".join(dec.reasons),
            round(float(opt_out.state.t_rack_avg_c.mean()), 3),
            round(float(opt_out.state.t_rack_max_c.max()), 3),
            round(float(opt_out.state.t_sup_c), 3),
            round(float(opt_out.state.t_chw_ret_c), 3),
            json.dumps(pred_racks),
            int(n_therm),
            int(len(viols)),
            round(float(base_out.p_cool_total_kw), 3),
            round(float(opt_out.p_cool_total_kw), 3),
            round(b_kwh, 4),
            round(o_kwh, 4),
            round(s_kwh, 4),
            round(step_pct, 3),
            round(float(opt_out.p_fan_kw), 3),
            round(float(opt_out.p_comp_kw), 3),
            round(float(opt_out.p_cdz_kw), 3),
            round(float(opt_out.p_chiller_kw), 3),
            round(float(opt_out.p_pump_kw), 3),
            round(float(opt_out.p_other_kw), 3),
            round(p_it, 3),
            POLICY_VERSION,
        )

        self.base_state = base_out.state
        self.opt_state = opt_out.state
        self.prev_opt_ctrl = hall_exec

        return row, {
            "baseline_p_cool_kw": float(base_out.p_cool_total_kw),
            "optimized_p_cool_kw": float(opt_out.p_cool_total_kw),
            "it_kw": p_it,
            "components_kw": {
                "fan": float(opt_out.p_fan_kw),
                "comp": float(opt_out.p_comp_kw),
                "crac_base": float(opt_out.p_cdz_kw - opt_out.p_fan_kw - opt_out.p_comp_kw),
                "chiller": float(opt_out.p_chiller_kw),
                "pump": float(opt_out.p_pump_kw),
                "other": float(opt_out.p_other_kw),
            },
            "exec_u18": u18_exec,
            "shield_intervened": bool(dec.intervened),
            "thermal_violations": int(n_therm),
            "total_violations": int(len(viols)),
        }
