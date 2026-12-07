
"""Seed synthetic preventive and corrective maintenance history."""

import asyncio
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.alert import Alert
from app.models.machine import Machine
from app.models.maintenance_record import MaintenanceRecord
from app.models.prediction import Prediction
from app.models.role import Role
from app.models.sensor import Sensor
from app.models.sensor_reading import SensorReading
from app.models.user import User
from app.schemas.maintenance_record import MaintenanceRecordCreate
from app.services.maintenance_record_service import (
    create_maintenance_record,
)


UTC = timezone.utc


def utc_datetime(day, hour, minute=0):
    return datetime(
        day[0],
        day[1],
        day[2],
        hour,
        minute,
        tzinfo=UTC,
    )


# ---------------------------------------------------------
# PREVENTIVE MAINTENANCE
# Eight historical tasks, one for each machine.
# ---------------------------------------------------------

PREVENTIVE_TASKS = [
    {
        "machine_code": "MOTOR-001",
        "description": (
            "Preventive inspection of conveyor motor, "
            "bearing lubrication and drive alignment."
        ),
        "status": "completed",
        "performed_at": utc_datetime((2026, 11, 18), 9),
    },
    {
        "machine_code": "PRESS-001",
        "description": (
            "Preventive inspection of hydraulic oil, "
            "filter condition and pressure circuit."
        ),
        "status": "completed",
        "performed_at": utc_datetime((2026, 11, 19), 9),
    },
    {
        "machine_code": "ROBOT-001",
        "description": (
            "Preventive inspection of robot joints, "
            "welding electrodes and safety mechanisms."
        ),
        "status": "verified",
        "performed_at": utc_datetime((2026, 11, 20), 11),
    },
    {
        "machine_code": "CNC-001",
        "description": (
            "Preventive inspection of spindle lubrication, "
            "tooling and cooling system."
        ),
        "status": "completed",
        "performed_at": utc_datetime((2026, 11, 21), 10),
    },
    {
        "machine_code": "PACK-001",
        "description": (
            "Preventive inspection of conveyor belt tension, "
            "rollers and drive assembly."
        ),
        "status": "completed",
        "performed_at": utc_datetime((2026, 11, 22), 14),
    },
    {
        "machine_code": "LABEL-001",
        "description": (
            "Preventive calibration of label positioning "
            "and optical detection sensors."
        ),
        "status": "verified",
        "performed_at": utc_datetime((2026, 11, 24), 10),
    },
    {
        "machine_code": "COMP-001",
        "description": (
            "Preventive inspection of compressor intake filter, "
            "condensate drainage and air connections."
        ),
        "status": "completed",
        "performed_at": utc_datetime((2026, 11, 25), 12),
    },
    {
        "machine_code": "PUMP-001",
        "description": (
            "Preventive inspection of cooling water pump, "
            "impeller, seals and flow circuit."
        ),
        "status": "completed",
        "performed_at": utc_datetime((2026, 11, 26), 12),
    },
]


# ---------------------------------------------------------
# CORRECTIVE MAINTENANCE
# Each task must be connected to its actual AI alert.
# ---------------------------------------------------------

CORRECTIVE_TASKS = [
    {
        "machine_code": "MOTOR-001",
        "sensor_name": "Motor Vibration",
        "reading_at": utc_datetime((2026, 11, 29), 10),
        "description": (
            "Corrective inspection of the conveyor drive "
            "following an AI-detected vibration anomaly. "
            "Bearing condition and motor alignment checked."
        ),
        "status": "completed",
        "performed_at": utc_datetime((2026, 11, 29), 10, 45),
    },
    {
        "machine_code": "COMP-001",
        "sensor_name": "Compressed Air Pressure",
        "reading_at": utc_datetime((2026, 11, 29), 12),
        "description": (
            "Corrective inspection of the compressed-air "
            "system following a low-pressure AI alert. "
            "Connections and pressure regulator inspected."
        ),
        "status": "completed",
        "performed_at": utc_datetime((2026, 11, 29), 12, 40),
    },
    {
        "machine_code": "PRESS-001",
        "sensor_name": "Hydraulic Pressure",
        "reading_at": utc_datetime((2026, 11, 29), 14),
        "description": (
            "Corrective investigation of the hydraulic "
            "pressure anomaly. Inspecting the pressure "
            "regulator, hydraulic filter and circuit."
        ),
        "status": "in_progress",
        "performed_at": None,
    },
    {
        "machine_code": "CNC-001",
        "sensor_name": "Spindle Temperature",
        "reading_at": utc_datetime((2026, 11, 29), 16),
        "description": (
            "Corrective inspection of CNC spindle temperature "
            "following an AI alert. Cooling and lubrication "
            "systems inspected."
        ),
        "status": "completed",
        "performed_at": utc_datetime((2026, 11, 29), 16, 40),
    },
    {
        "machine_code": "PUMP-001",
        "sensor_name": "Cooling Water Flow Rate",
        "reading_at": utc_datetime((2026, 11, 29), 18),
        "description": (
            "Corrective maintenance planned after an AI alert "
            "indicated reduced cooling-water flow. Pump "
            "impeller and suction circuit require inspection."
        ),
        "status": "planned",
        "performed_at": None,
    },
]


def record_identity(data):
    """Return a stable identity for duplicate detection."""

    if data["alert_id"] is not None:
        return ("alert", data["alert_id"])

    return (
        "routine",
        data["machine_id"],
        data["maintenance_type"],
        data["description"],
    )


def record_values(record):
    return (
        record.machine_id,
        record.alert_id,
        record.performed_by_user_id,
        record.maintenance_type,
        record.description,
        record.status,
        record.performed_at,
    )


def expected_values(data):
    return (
        data["machine_id"],
        data["alert_id"],
        data["performed_by_user_id"],
        data["maintenance_type"],
        data["description"],
        data["status"],
        data["performed_at"],
    )


async def find_matching_ai_alert(
    db,
    machine_code,
    sensor_name,
    reading_at,
):
    """Find the alert generated from a specific anomalous reading."""

    statement = (
        select(Alert)
        .join(
            Prediction,
            Alert.prediction_id == Prediction.id,
        )
        .join(
            SensorReading,
            Prediction.source_reading_id == SensorReading.id,
        )
        .join(
            Sensor,
            Alert.sensor_id == Sensor.id,
        )
        .join(
            Machine,
            Sensor.machine_id == Machine.id,
        )
        .where(
            Machine.code == machine_code,
            Sensor.name == sensor_name,
            SensorReading.recorded_at == reading_at,
            Prediction.is_anomaly.is_(True),
        )
    )

    result = await db.execute(statement)

    return result.scalar_one_or_none()


async def seed_demo_maintenance():
    # -----------------------------------------------------
    # 1. STRICT DATABASE SAFETY GUARD
    # -----------------------------------------------------

    database_url = make_url(settings.database_url)

    if (
        settings.environment.strip().lower() != "demo"
        or database_url.database != "factorypulse_demo"
    ):
        raise SystemExit(
            "REFUSED: expected environment=demo "
            "and database=factorypulse_demo."
        )

    print("FactoryPulse maintenance history generator")
    print("Database: factorypulse_demo")

    async with AsyncSessionLocal() as db:
        try:
            # -------------------------------------------------
            # 2. LOAD REQUIRED MACHINES
            # -------------------------------------------------

            required_codes = {
                task["machine_code"]
                for task in PREVENTIVE_TASKS
            } | {
                task["machine_code"]
                for task in CORRECTIVE_TASKS
            }

            result = await db.execute(
                select(Machine).where(
                    Machine.code.in_(required_codes)
                )
            )

            machines = {
                machine.code: machine
                for machine in result.scalars().all()
            }

            if set(machines) != required_codes:
                missing = sorted(required_codes - set(machines))
                raise RuntimeError(
                    f"Missing demo machines: {missing}"
                )

            # -------------------------------------------------
            # 3. FIND THE ACTIVE DEMO TECHNICIAN
            # -------------------------------------------------

            result = await db.execute(
                select(User)
                .join(Role, User.role_id == Role.id)
                .where(
                    User.email == "technician@factorypulse.local",
                    User.is_active.is_(True),
                    Role.name == "technician",
                )
            )

            technician = result.scalar_one_or_none()

            if technician is None:
                raise RuntimeError(
                    "Active demo technician account was not found "
                    "with the technician role."
                )

            # -------------------------------------------------
            # 4. RESOLVE ALL FIVE REAL AI ALERTS
            # -------------------------------------------------

            resolved_alerts = {}

            for task in CORRECTIVE_TASKS:
                alert = await find_matching_ai_alert(
                    db,
                    machine_code=task["machine_code"],
                    sensor_name=task["sensor_name"],
                    reading_at=task["reading_at"],
                )

                if alert is None:
                    raise RuntimeError(
                        "Could not find the expected AI alert for "
                        f"{task['machine_code']} / "
                        f"{task['sensor_name']} / "
                        f"{task['reading_at'].isoformat()}."
                    )

                resolved_alerts[
                    task["machine_code"]
                ] = alert

            alert_ids = [
                alert.id
                for alert in resolved_alerts.values()
            ]

            if len(set(alert_ids)) != len(CORRECTIVE_TASKS):
                raise RuntimeError(
                    "Expected five distinct AI alerts, "
                    "but duplicate alert references were found."
                )

            print(f"Machines validated: {len(machines)}")
            print(f"AI alerts resolved: {len(resolved_alerts)}")
            print(f"Technician: {technician.email}")

            # -------------------------------------------------
            # 5. BUILD THE MAINTENANCE RECORD PLAN
            # -------------------------------------------------

            maintenance_plan = []

            # Eight preventive records.
            for task in PREVENTIVE_TASKS:
                machine = machines[task["machine_code"]]

                maintenance_plan.append({
                    "machine_id": machine.id,
                    "alert_id": None,
                    "performed_by_user_id": technician.id,
                    "maintenance_type": "preventive",
                    "description": task["description"],
                    "status": task["status"],
                    "performed_at": task["performed_at"],
                })

            # Five corrective records linked to real AI alerts.
            for task in CORRECTIVE_TASKS:
                machine = machines[task["machine_code"]]
                alert = resolved_alerts[task["machine_code"]]

                # Planned work has not yet been performed.
                # In-progress work is assigned to the technician,
                # but does not have a completion timestamp.
                if task["status"] == "planned":
                    performer_id = None
                else:
                    performer_id = technician.id

                maintenance_plan.append({
                    "machine_id": machine.id,
                    "alert_id": alert.id,
                    "performed_by_user_id": performer_id,
                    "maintenance_type": "corrective",
                    "description": task["description"],
                    "status": task["status"],
                    "performed_at": task["performed_at"],
                })

            # -------------------------------------------------
            # 6. LOAD EXISTING MAINTENANCE RECORDS
            # -------------------------------------------------

            machine_ids = [
                machine.id
                for machine in machines.values()
            ]

            result = await db.execute(
                select(MaintenanceRecord).where(
                    MaintenanceRecord.machine_id.in_(machine_ids)
                )
            )

            existing_by_identity = defaultdict(list)

            for record in result.scalars().all():
                identity = record_identity({
                    "machine_id": record.machine_id,
                    "alert_id": record.alert_id,
                    "maintenance_type": record.maintenance_type,
                    "description": record.description,
                })

                existing_by_identity[identity].append(record)

            # -------------------------------------------------
            # 7. CREATE OR VERIFY RECORDS
            # -------------------------------------------------

            created_count = 0
            existing_count = 0
            status_counts = defaultdict(int)

            for data in maintenance_plan:
                identity = record_identity(data)
                matches = existing_by_identity.get(identity, [])

                if len(matches) > 1:
                    raise RuntimeError(
                        f"Duplicate maintenance records detected: "
                        f"{identity}"
                    )

                if matches:
                    existing = matches[0]

                    if record_values(existing) != expected_values(data):
                        raise RuntimeError(
                            "An existing maintenance record differs "
                            f"from the expected demo data: {identity}. "
                            "It was left unchanged."
                        )

                    existing_count += 1
                    status_counts[existing.status] += 1

                    continue

                maintenance_data = MaintenanceRecordCreate(
                    **data
                )

                record = await create_maintenance_record(
                    db,
                    maintenance_data,
                )

                existing_by_identity[identity].append(record)

                created_count += 1
                status_counts[record.status] += 1

                print(
                    f"Created maintenance #{record.id}: "
                    f"{record.maintenance_type} / "
                    f"{record.status}"
                )

            # -------------------------------------------------
            # 8. FINAL SUMMARY
            # -------------------------------------------------

            print("\n----------------------------------")
            print("DEMO MAINTENANCE SEED COMPLETED")
            print("----------------------------------")
            print(f"Maintenance records planned: {len(maintenance_plan)}")
            print(f"New records created: {created_count}")
            print(f"Existing records preserved: {existing_count}")
            print(f"Preventive records: {len(PREVENTIVE_TASKS)}")
            print(f"Corrective records: {len(CORRECTIVE_TASKS)}")
            print(f"Linked AI alerts: {len(resolved_alerts)}")

            print("\nMaintenance statuses:")

            for status in (
                "planned",
                "in_progress",
                "completed",
                "verified",
                "cancelled",
            ):
                print(
                    f"  {status}: {status_counts[status]}"
                )

            print(
                "\nNOTICE: All maintenance records are "
                "synthetic demonstration data."
            )

            print(
                "AI alert statuses were not modified."
            )

        except Exception:
            await db.rollback()
            raise


if __name__ == "__main__":
    asyncio.run(seed_demo_maintenance())
