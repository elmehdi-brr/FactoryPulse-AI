
"""Generate synthetic historical sensor readings and run FactoryPulse AI."""

import asyncio
import math
import random
import zlib

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.ai.baseline import StatisticalZScoreEngine
from app.ai.processing import AIProcessingStatus
from app.models.alert import Alert
from app.models.ai_processing_state import AIProcessingState
from app.models.machine import Machine
from app.models.notification import Notification
from app.models.prediction import Prediction
from app.models.sensor import Sensor
from app.models.sensor_reading import SensorReading
from app.services.ai_automation_service import process_sensor_reading


# ---------------------------------------------------------
# DEMO DATASET CONFIGURATION
# ---------------------------------------------------------

UTC = timezone.utc

# Fixed window: 14 complete days, hourly measurements.
# Fixed dates make repeated runs deterministic.
DEMO_START = datetime(2026, 11, 16, 0, 0, tzinfo=UTC)
HISTORY_HOURS = 14 * 24
DEMO_END = DEMO_START + timedelta(hours=HISTORY_HOURS - 1)

# Only the latest 72 hours are passed through the AI pipeline.
AI_PROCESSING_HOURS = 72
AI_PROCESSING_START = (
    DEMO_END - timedelta(hours=AI_PROCESSING_HOURS - 1)
)

MODEL_NAME = StatisticalZScoreEngine.model_name
MODEL_VERSION = StatisticalZScoreEngine.model_version


# ---------------------------------------------------------
# SENSOR OPERATING PROFILES
#
# Key: (machine code, sensor name)
# Value: (sensor type, unit, normal mean, normal variation)
# ---------------------------------------------------------

SENSOR_PROFILES = {
    ("MOTOR-001", "Motor Temperature"):
        ("temp", "°C", 68.0, 1.2),
    ("MOTOR-001", "Motor Vibration"):
        ("vibration", "mm/s", 2.0, 0.12),
    ("MOTOR-001", "Motor Electrical Current"):
        ("current", "A", 22.0, 0.8),

    ("PRESS-001", "Hydraulic Oil Temperature"):
        ("temp", "°C", 56.0, 1.0),
    ("PRESS-001", "Hydraulic Pressure"):
        ("pressure", "bar", 125.0, 1.5),
    ("PRESS-001", "Press Vibration"):
        ("vibration", "mm/s", 2.3, 0.14),

    ("ROBOT-001", "Robot Motor Temperature"):
        ("temp", "°C", 62.0, 1.1),
    ("ROBOT-001", "Robot Electrical Current"):
        ("current", "A", 18.0, 0.7),
    ("ROBOT-001", "Robot Vibration"):
        ("vibration", "mm/s", 1.9, 0.12),

    ("CNC-001", "Spindle Temperature"):
        ("temp", "°C", 58.0, 1.0),
    ("CNC-001", "Spindle Vibration"):
        ("vibration", "mm/s", 1.6, 0.10),
    ("CNC-001", "Spindle Speed"):
        ("rpm", "rpm", 2800.0, 25.0),

    ("PACK-001", "Packaging Motor Temperature"):
        ("temp", "°C", 55.0, 0.9),
    ("PACK-001", "Packaging Conveyor Vibration"):
        ("vibration", "mm/s", 1.4, 0.09),
    ("PACK-001", "Packaging Motor Current"):
        ("current", "A", 12.0, 0.5),

    ("LABEL-001", "Labeler Motor Temperature"):
        ("temp", "°C", 53.0, 0.9),
    ("LABEL-001", "Labeler Motor Current"):
        ("current", "A", 7.0, 0.4),
    ("LABEL-001", "Labeling Line Speed"):
        ("speed", "m/min", 24.0, 0.8),

    ("COMP-001", "Compressor Discharge Temperature"):
        ("temp", "°C", 78.0, 1.2),
    ("COMP-001", "Compressed Air Pressure"):
        ("pressure", "bar", 7.2, 0.13),
    ("COMP-001", "Compressor Vibration"):
        ("vibration", "mm/s", 2.5, 0.15),

    ("PUMP-001", "Pump Motor Temperature"):
        ("temp", "°C", 52.0, 0.9),
    ("PUMP-001", "Cooling Water Pressure"):
        ("pressure", "bar", 3.5, 0.12),
    ("PUMP-001", "Cooling Water Flow Rate"):
        ("flow", "m3/h", 18.0, 0.6),
}


# ---------------------------------------------------------
# CONTROLLED SYNTHETIC ANOMALIES
#
# These values are injected into otherwise normal data.
# The actual AI engine decides whether they are anomalies.
# ---------------------------------------------------------

ANOMALIES = {
    ("MOTOR-001", "Motor Vibration"): {
        datetime(2026, 11, 29, 10, 0, tzinfo=UTC): 4.2,
    },
    ("COMP-001", "Compressed Air Pressure"): {
        datetime(2026, 11, 29, 12, 0, tzinfo=UTC): 5.6,
    },
    ("PRESS-001", "Hydraulic Pressure"): {
        datetime(2026, 11, 29, 14, 0, tzinfo=UTC): 116.5,
    },
    ("CNC-001", "Spindle Temperature"): {
        datetime(2026, 11, 29, 16, 0, tzinfo=UTC): 64.0,
    },
    ("PUMP-001", "Cooling Water Flow Rate"): {
        datetime(2026, 11, 29, 18, 0, tzinfo=UTC): 14.5,
    },
}


def generate_sensor_value(
    rng: random.Random,
    timestamp: datetime,
    hour_index: int,
    mean: float,
    variation: float,
    phase: float,
) -> float:
    """Generate bounded normal operating variation."""

    noise = rng.uniform(
        -1.45 * variation,
        1.45 * variation,
    )

    daily_cycle = (
        0.20
        * variation
        * math.sin(
            (2.0 * math.pi * timestamp.hour / 24.0)
            + phase
        )
    )

    gradual_drift = (
        0.12
        * variation
        * hour_index
        / (HISTORY_HOURS - 1)
    )

    value = mean + noise + daily_cycle + gradual_drift

    return round(max(value, 0.001), 3)


async def seed_demo_history() -> None:

    # Strict database safety guard.
    database_url = settings.database_url
    from sqlalchemy.engine import make_url

    parsed_url = make_url(database_url)

    if (
        settings.environment.strip().lower() != "demo"
        or parsed_url.database != "factorypulse_demo"
    ):
        raise SystemExit(
            "REFUSED: expected environment=demo "
            "and database=factorypulse_demo."
        )

    print("FactoryPulse synthetic history generator")
    print("Database: factorypulse_demo")
    print(f"Historical window: {DEMO_START.isoformat()} to {DEMO_END.isoformat()}")
    print(
        f"AI processing window: "
        f"{AI_PROCESSING_START.isoformat()} to {DEMO_END.isoformat()}"
    )

    async with AsyncSessionLocal() as db:
        try:
            # -------------------------------------------------
            # 1. Load and validate all expected sensors.
            # -------------------------------------------------

            result = await db.execute(
                select(Sensor, Machine.code)
                .join(Machine, Machine.id == Sensor.machine_id)
                .order_by(Machine.code, Sensor.id)
            )

            sensor_rows = result.all()

            actual_keys = {
                (machine_code, sensor.name)
                for sensor, machine_code in sensor_rows
            }

            expected_keys = set(SENSOR_PROFILES)

            if actual_keys != expected_keys:
                missing = sorted(expected_keys - actual_keys)
                extra = sorted(actual_keys - expected_keys)

                raise RuntimeError(
                    "Sensor inventory does not match the demo profiles.\n"
                    f"Missing: {missing}\n"
                    f"Unexpected: {extra}"
                )

            sensors_by_id = {}
            sensor_ids = []

            for sensor, machine_code in sensor_rows:
                key = (machine_code, sensor.name)

                expected_type, expected_unit, _, _ = (
                    SENSOR_PROFILES[key]
                )

                if (
                    sensor.sensor_type != expected_type
                    or sensor.unit != expected_unit
                ):
                    raise RuntimeError(
                        f"Unexpected configuration for {key}: "
                        f"type={sensor.sensor_type}, "
                        f"unit={sensor.unit}"
                    )

                sensors_by_id[sensor.id] = (
                    machine_code,
                    sensor,
                )
                sensor_ids.append(sensor.id)

            print(f"Validated sensors: {len(sensor_ids)}")

            # -------------------------------------------------
            # 2. Find existing readings in the fixed window.
            # -------------------------------------------------

            existing_result = await db.execute(
                select(
                    SensorReading.sensor_id,
                    SensorReading.recorded_at,
                ).where(
                    SensorReading.sensor_id.in_(sensor_ids),
                    SensorReading.recorded_at >= DEMO_START,
                    SensorReading.recorded_at <= DEMO_END,
                )
            )

            existing_keys = set()

            for sensor_id, recorded_at in existing_result.all():
                key = (sensor_id, recorded_at)

                if key in existing_keys:
                    raise RuntimeError(
                        "Duplicate sensor/timestamp records found: "
                        f"{key}"
                    )

                existing_keys.add(key)

            # -------------------------------------------------
            # 3. Generate missing historical readings.
            # -------------------------------------------------

            pending_readings = []

            for sensor, machine_code in sensor_rows:
                key = (machine_code, sensor.name)

                _, _, mean, variation = SENSOR_PROFILES[key]

                seed = zlib.crc32(
                    f"{machine_code}|{sensor.name}".encode("utf-8")
                )

                rng = random.Random(seed)

                phase = (
                    (seed % 360)
                    * math.pi
                    / 180.0
                )

                overrides = ANOMALIES.get(key, {})

                for hour_index in range(HISTORY_HOURS):
                    timestamp = (
                        DEMO_START
                        + timedelta(hours=hour_index)
                    )

                    # Generate the normal value deterministically.
                    # This also keeps RNG progression stable on reruns.
                    value = generate_sensor_value(
                        rng=rng,
                        timestamp=timestamp,
                        hour_index=hour_index,
                        mean=mean,
                        variation=variation,
                        phase=phase,
                    )

                    # Apply controlled abnormal values where defined.
                    if timestamp in overrides:
                        value = overrides[timestamp]

                    reading_key = (sensor.id, timestamp)

                    # Never replace an existing reading.
                    if reading_key in existing_keys:
                        continue

                    pending_readings.append(
                        SensorReading(
                            sensor_id=sensor.id,
                            value=value,
                            recorded_at=timestamp,
                        )
                    )

                    existing_keys.add(reading_key)

            readings_created = len(pending_readings)

            if pending_readings:
                db.add_all(pending_readings)
                await db.commit()

            print(f"New historical readings: {readings_created}")
            print(
                f"Existing historical readings preserved: "
                f"{len(sensor_ids) * HISTORY_HOURS - readings_created}"
            )

            # -------------------------------------------------
            # 4. Load the most recent 72 hours for AI processing.
            # -------------------------------------------------

            reading_result = await db.execute(
                select(SensorReading)
                .where(
                    SensorReading.sensor_id.in_(sensor_ids),
                    SensorReading.recorded_at >= AI_PROCESSING_START,
                    SensorReading.recorded_at <= DEMO_END,
                )
                .order_by(
                    SensorReading.recorded_at.asc(),
                    SensorReading.sensor_id.asc(),
                    SensorReading.id.asc(),
                )
            )

            readings_to_process = list(
                reading_result.scalars().all()
            )

            if not readings_to_process:
                raise RuntimeError(
                    "No readings found in the AI processing window."
                )

            reading_ids = [
                reading.id
                for reading in readings_to_process
            ]

            # -------------------------------------------------
            # 5. Load existing processing states.
            # -------------------------------------------------

            state_result = await db.execute(
                select(
                    AIProcessingState.source_reading_id,
                    AIProcessingState.status,
                ).where(
                    AIProcessingState.source_reading_id.in_(
                        reading_ids
                    ),
                    AIProcessingState.model_name == MODEL_NAME,
                    AIProcessingState.model_version == MODEL_VERSION,
                )
            )

            processing_states = {
                reading_id: status
                for reading_id, status in state_result.all()
            }

            terminal_statuses = {
                AIProcessingStatus.SUCCEEDED.value,
                AIProcessingStatus.SKIPPED.value,
            }

            # -------------------------------------------------
            # 6. Run the real FactoryPulse AI processing service.
            # -------------------------------------------------

            processed_count = 0
            already_processed_count = 0
            disabled_count = 0

            total = len(readings_to_process)

            print(f"\nAI readings to evaluate: {total}")
            print(f"Model: {MODEL_NAME} {MODEL_VERSION}")
            print("Starting chronological AI processing...\n")

            for index, reading in enumerate(
                readings_to_process,
                start=1,
            ):
                existing_status = processing_states.get(reading.id)

                if existing_status in terminal_statuses:
                    already_processed_count += 1
                    continue

                prediction = await process_sensor_reading(
                    db,
                    reading,
                )

                processed_count += 1

                if prediction is None:
                    disabled_count += 1

                if index % 100 == 0 or index == total:
                    print(
                        f"Progress: {index}/{total} | "
                        f"processed now: {processed_count} | "
                        f"already complete: {already_processed_count}"
                    )

            # -------------------------------------------------
            # 7. Summarize actual predictions, alerts and notices.
            # -------------------------------------------------

            prediction_result = await db.execute(
                select(Prediction)
                .join(
                    SensorReading,
                    Prediction.source_reading_id
                    == SensorReading.id,
                )
                .where(
                    SensorReading.sensor_id.in_(sensor_ids),
                    SensorReading.recorded_at >= AI_PROCESSING_START,
                    SensorReading.recorded_at <= DEMO_END,
                    Prediction.model_name == MODEL_NAME,
                    Prediction.model_version == MODEL_VERSION,
                )
                .order_by(Prediction.predicted_at)
            )

            predictions = list(
                prediction_result.scalars().all()
            )

            anomaly_predictions = [
                prediction
                for prediction in predictions
                if prediction.is_anomaly
            ]

            prediction_ids = [
                prediction.id
                for prediction in predictions
            ]

            if prediction_ids:
                alert_result = await db.execute(
                    select(Alert).where(
                        Alert.prediction_id.in_(prediction_ids)
                    )
                )

                alerts = list(
                    alert_result.scalars().all()
                )
            else:
                alerts = []

            alert_ids = [alert.id for alert in alerts]

            if alert_ids:
                notification_count = await db.scalar(
                    select(func.count(Notification.id)).where(
                        Notification.alert_id.in_(alert_ids)
                    )
                )
            else:
                notification_count = 0

            alert_by_prediction = {
                alert.prediction_id: alert
                for alert in alerts
            }

            print("\n----------------------------------")
            print("DEMO HISTORY GENERATION COMPLETED")
            print("----------------------------------")
            print(f"Sensors: {len(sensor_ids)}")
            print(
                f"Historical readings in dataset: "
                f"{len(sensor_ids) * HISTORY_HOURS}"
            )
            print(
                f"AI processing window readings: {total}"
            )
            print(f"Processed in this run: {processed_count}")
            print(
                f"Previously completed/skipped: "
                f"{already_processed_count}"
            )
            print(f"AI-disabled readings: {disabled_count}")
            print(f"Predictions in processing window: {len(predictions)}")
            print(f"Detected anomalies: {len(anomaly_predictions)}")
            print(f"Alerts in processing window: {len(alerts)}")
            print(f"In-app notifications: {notification_count}")

            if anomaly_predictions:
                print("\nDetected anomaly details:")

                for prediction in anomaly_predictions:
                    machine_code, sensor = sensors_by_id[
                        prediction.sensor_id
                    ]

                    alert = alert_by_prediction.get(
                        prediction.id
                    )

                    score = (
                        "unavailable"
                        if prediction.anomaly_score is None
                        else f"{prediction.anomaly_score:.2f}"
                    )

                    severity = (
                        alert.severity.upper()
                        if alert is not None
                        else "NO ALERT"
                    )

                    print(
                        f"- {machine_code} / {sensor.name} | "
                        f"score={score} | "
                        f"severity={severity}"
                    )

            print(
                "\nNOTICE: All generated measurements are "
                "synthetic demonstration data."
            )

        except Exception:
            await db.rollback()
            raise


if __name__ == "__main__":
    asyncio.run(seed_demo_history())
