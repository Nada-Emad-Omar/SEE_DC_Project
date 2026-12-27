"""Central configuration loader for SEE DC Integrated Digital Twin Platform."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PLATFORM_ROOT = Path(__file__).resolve().parent.parent
# Load platform .env first; fall back to existing iot_db/.env WITHOUT copying secrets to disk
load_dotenv(PLATFORM_ROOT / ".env", override=False)
_LEGACY_ENV = PLATFORM_ROOT.parent / "iot_db" / ".env"
if _LEGACY_ENV.exists():
    load_dotenv(_LEGACY_ENV, override=False)


def _bool_env(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class MQTTProfile:
    name: str
    host: str
    port: int
    transport: str
    ws_path: str
    use_tls: bool
    username: str | None
    password: str | None
    topic: str
    qos: int
    keepalive: int
    clean_session: bool
    client_id: str | None


def get_mqtt_profile(broker: str | None = None, prompt_if_missing: bool = False) -> MQTTProfile:
    """Resolve MQTT connection settings for either `hivemq` or `local` broker."""
    selected = (broker or os.getenv("MQTT_BROKER_PROFILE") or "").strip().lower()
    if not selected and prompt_if_missing:
        ans = input("Select MQTT broker [1=hivemq (mqtt-dashboard.com:8884 WSS), 2=local (127.0.0.1:1883 TCP)]: ").strip().lower()
        selected = "local" if ans in {"2", "local", "mosquitto"} else "hivemq"
    if not selected:
        selected = "hivemq"

    topic = os.getenv("MQTT_TOPIC", "dc/gateway/tick")
    qos = int(os.getenv("MQTT_QOS", "1"))
    keepalive = int(os.getenv("MQTT_KEEPALIVE", "60"))
    clean_session = _bool_env("MQTT_CLEAN_SESSION", True)
    client_id = (os.getenv("MQTT_CLIENT_ID") or "").strip() or None

    if selected in {"local", "mosquitto"}:
        return MQTTProfile(
            name="local",
            host=os.getenv("LOCAL_MQTT_HOST", "127.0.0.1"),
            port=int(os.getenv("LOCAL_MQTT_PORT", "1883")),
            transport=os.getenv("LOCAL_MQTT_TRANSPORT", "tcp").strip().lower(),
            ws_path="/mqtt",
            use_tls=_bool_env("LOCAL_MQTT_TLS", False),
            username=None,
            password=None,
            topic=topic,
            qos=qos,
            keepalive=keepalive,
            clean_session=clean_session,
            client_id=client_id,
        )

    return MQTTProfile(
        name="hivemq",
        host=os.getenv("MQTT_HOST", "mqtt-dashboard.com"),
        port=int(os.getenv("MQTT_PORT", "8884")),
        transport=os.getenv("MQTT_TRANSPORT", "websockets").strip().lower(),
        ws_path=os.getenv("MQTT_WS_PATH", "/mqtt") or "/mqtt",
        use_tls=_bool_env("MQTT_TLS", True),
        username=os.getenv("MQTT_USERNAME") or None,
        password=os.getenv("MQTT_PASSWORD") or None,
        topic=topic,
        qos=qos,
        keepalive=keepalive,
        clean_session=clean_session,
        client_id=client_id,
    )


def get_paths() -> dict[str, Path]:
    ds_root = Path(os.getenv("WORKSPACE_DATASET_ROOT", str(PLATFORM_ROOT.parent)))
    team_v2 = Path(os.getenv("TEAM_DATA_V2_DIR", str(ds_root / "team_data_v2")))
    phys_dir = Path(os.getenv("PHYSICS_SIM_DIR", str(ds_root / "physics_sim_rl")))
    return {
        "dataset_root": ds_root,
        "team_data_v2": team_v2,
        "physics_sim_dir": phys_dir,
        "model1_parquet": team_v2 / "01_for_Nada_Model1_Temp_and_MPC" / "model1_server_temp_5m.parquet",
        "model1_schema": team_v2 / "01_for_Nada_Model1_Temp_and_MPC" / "model1_schema.json",
        "model1_scaler": team_v2 / "01_for_Nada_Model1_Temp_and_MPC" / "model1_scaler.joblib",
        "model2_parquet": team_v2 / "02_for_Youmna_Model2_Cooling_and_Model3_Anomaly" / "model2_cooling_power_5m.parquet",
        "model3_bundle": Path(
            os.getenv(
                "MODEL3_BUNDLE_PATH",
                str(
                    team_v2
                    / "02_for_Youmna_Model2_Cooling_and_Model3_Anomaly"
                    / "AnomalyDetection"
                    / "model3_results_final"
                    / "saved_models"
                    / "model3_anomaly_detector_final.joblib"
                ),
            )
        ),
        "model3_script_dir": team_v2 / "02_for_Youmna_Model2_Cooling_and_Model3_Anomaly" / "AnomalyDetection",
        "topology_csv": team_v2 / "04_for_Aya_IoT_Pipeline" / "topology_verified_racks_only.csv",
        "physics_params_v2": phys_dir / "results_v2" / "physics_params_v2.json",
        "split_crac_weights": phys_dir / "results_v2" / "crac_chiller_level" / "pol_crac_only_16.npz",
        "split_chiller_weights": phys_dir / "results_v2" / "crac_chiller_level" / "pol_chiller_only_2.npz",
        "crac_chiller_results": phys_dir / "results_v2" / "crac_chiller_level",
        "hotspot_artifact": PLATFORM_ROOT / "models" / "hotspot_detection" / "artifacts" / "model1_hotspot_bundle.joblib",
    }


def get_database_url() -> str | None:
    return os.getenv("DATABASE_URL") or None


# Verified Marconi100 hardware constraints (shared across generator, shield, API)
RACK_IDS = (9, 10, 25, 26, 41, 42)
CRAC_IDS = ("cdz1", "cdz2", "cdz3", "cdz4", "cdz5", "cdz6")
FC_CAPABLE_CRACS = ("cdz1", "cdz2", "cdz3", "cdz4")
NO_FC_CRACS = ("cdz5", "cdz6")
MIN_FAN_SPEED_PCT = 60.0
HOTSPOT_WARN_C = 27.0
HOTSPOT_HARD_C = 30.0
HOTSPOT_CRIT_ASHRAE_C = 32.0
GPU_HARD_MAX_C = 85.0
STEP_MINUTES = 5
STEP_HOURS = STEP_MINUTES / 60.0
