
"""Seed synthetic production runs and downtime events for the demo factory."""

import asyncio
import zlib

from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from random import Random

from sqlalchemy import select
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.downtime_event import DowntimeEvent
from app.models.machine import Machine
from app.models.production_line import ProductionLine
from app.models.production_run import ProductionRun
from app.schemas.downtime_event import DowntimeEventCreate
from app.schemas.production_run import ProductionRunCreate
from app.services.downtime_event_service import (
    create_downtime_event,
    validate_downtime_timing,
    validate_machine_for_production_run,
)
from app.services.production_run_service import create_production_run


# ---------------------------------------------------------
# DATASET CONFIGURATION
# ---------------------------------------------------------

UTC = timezone.utc

DEMO_START_DATE = date(2026, 11, 16)
DEMO_DAYS = 14

# Two non-overlapping eight-hour shifts, stored in UTC.
# During this period, Morocco's local time is UTC+1.
SHIFTS = {
    "A": (time(5, 0), time(13, 0)),
    "B": (time(13, 30), time(21, 30)),
}

LINE_PROFILES = {
    "LINE-01": {
        "target_quantity": 520,
        "ideal_cycle_time_seconds": 48.0,
    },
    "LINE-02": {
        "target_quantity": 620,
        "ideal_cycle_time_seconds": 40.0,
    },
}


# ---------------------------------------------------------
# DOWNTIME SCENARIOS
#
# Each event is connected to a production run.
# Utility interruptions deliberately have machine_code=None.
# ---------------------------------------------------------

DOWNTIME_EVENTS = [
    {
        "line_code": "LINE-01",
        "day": date(2026, 11, 17),
        "shift": "A",
        "hour": 9,
        "minute": 20,
        "duration": 25,
        "machine_code": "MOTOR-001",
        "category": "unplanned",
        "reason": "Conveyor drive vibration investigation",
        "notes": "Synthetic event: inspection of the conveyor drive after increased vibration.",
    },
    {
        "line_code": "LINE-01",
        "day": date(2026, 11, 19),
        "shift": "A",
        "hour": 11,
        "minute": 10,
        "duration": 20,
        "machine_code": "PRESS-001",
        "category": "unplanned",
        "reason": "Hydraulic pressure stability inspection",
        "notes": "Synthetic event: hydraulic circuit inspection and pressure verification.",
    },
    {
        "line_code": "LINE-01",
        "day": date(2026, 11, 21),
        "shift": "B",
        "hour": 14,
        "minute": 0,
        "duration": 35,
        "machine_code": "CNC-001",
        "category": "planned",
        "reason": "Planned spindle tool change",
        "notes": "Synthetic event: scheduled CNC tooling replacement.",
    },
    {
        "line_code": "LINE-01",
        "day": date(2026, 11, 23),
        "shift": "A",
        "hour": 10,
        "minute": 15,
        "duration": 20,
        "machine_code": "ROBOT-001",
        "category": "planned",
        "reason": "Robot welding electrode replacement",
        "notes": "Synthetic event: scheduled welding electrode replacement.",
    },
    {
        "line_code": "LINE-01",
        "day": date(2026, 11, 25),
        "shift": "B",
        "hour": 15,
        "minute": 10,
        "duration": 40,
        "machine_code": "MOTOR-001",
        "category": "unplanned",
        "reason": "Unexpected motor bearing noise",
        "notes": "Synthetic event: investigation of abnormal noise from the conveyor drive.",
    },
    {
        "line_code": "LINE-01",
        "day": date(2026, 11, 27),
        "shift": "A",
        "hour": 8,
        "minute": 35,
        "duration": 25,
        "machine_code": "PRESS-001",
        "category": "planned",
        "reason": "Hydraulic filter inspection",
        "notes": "Synthetic event: planned hydraulic filter inspection.",
    },
    {
        "line_code": "LINE-01",
        "day": date(2026, 11, 29),
        "shift": "A",
        "hour": 10,
        "minute": 5,
        "duration": 35,
        "machine_code": "MOTOR-001",
        "category": "unplanned",
        "reason": "Elevated conveyor vibration investigation",
        "notes": "Synthetic event associated with the motor vibration AI alert at 10:00 UTC.",
    },
    {
        "line_code": "LINE-01",
        "day": date(2026, 11, 29),
        "shift": "A",
        "hour": 12,
        "minute": 5,
        "duration": 25,
        "machine_code": None,
        "category": "unplanned",
        "reason": "Compressed-air supply pressure investigation",
        "notes": "Synthetic site-level interruption associated with COMP-001 in the Utilities Area.",
    },
    {
        "line_code": "LINE-01",
        "day": date(2026, 11, 29),
        "shift": "B",
        "hour": 14,
        "minute": 5,
        "duration": 20,
        "machine_code": "PRESS-001",
        "category": "unplanned",
        "reason": "Hydraulic pressure anomaly investigation",
        "notes": "Synthetic event associated with the hydraulic pressure AI alert at 14:00 UTC.",
    },
    {
        "line_code": "LINE-01",
        "day": date(2026, 11, 29),
        "shift": "B",
        "hour": 16,
        "minute": 5,
        "duration": 30,
        "machine_code": "CNC-001",
        "category": "unplanned",
        "reason": "Spindle temperature anomaly investigation",
        "notes": "Synthetic event associated with the spindle temperature AI alert at 16:00 UTC.",
    },
    {
        "line_code": "LINE-02",
        "day": date(2026, 11, 18),
        "shift": "A",
        "hour": 10,
        "minute": 30,
        "duration": 20,
        "machine_code": "PACK-001",
        "category": "planned",
        "reason": "Packaging conveyor belt adjustment",
        "notes": "Synthetic event: scheduled conveyor belt adjustment.",
    },
    {
        "line_code": "LINE-02",
        "day": date(2026, 11, 20),
        "shift": "B",
        "hour": 14,
        "minute": 0,
        "duration": 25,
        "machine_code": "LABEL-001",
        "category": "planned",
        "reason": "Label roll replacement",
        "notes": "Synthetic event: replacement of packaging label material.",
    },
    {
        "line_code": "LINE-02",
        "day": date(2026, 11, 22),
        "shift": "A",
        "hour": 11,
        "minute": 0,
        "duration": 35,
        "machine_code": "PACK-001",
        "category": "unplanned",
        "reason": "Packaging roller obstruction",
        "notes": "Synthetic event: inspection and removal of a conveyor roller obstruction.",
    },
    {
        "line_code": "LINE-02",
        "day": date(2026, 11, 24),
        "shift": "B",
        "hour": 13,
        "minute": 40,
        "duration": 20,
        "machine_code": "LABEL-001",
        "category": "planned",
        "reason": "Label sensor calibration",
        "notes": "Synthetic event: scheduled label position sensor calibration.",
    },
    {
        "line_code": "LINE-02",
        "day": date(2026, 11, 26),
        "shift": "A",
        "hour": 9,
        "minute": 15,
        "duration": 30,
        "machine_code": "PACK-001",
        "category": "unplanned",
        "reason": "Packaging motor overload inspection",
        "notes": "Synthetic event: packaging conveyor motor inspection.",
    },
    {
        "line_code": "LINE-02",
        "day": date(2026, 11, 28),
        "shift": "B",
        "hour": 15,
        "minute": 0,
        "duration": 20,
        "machine_code": "LABEL-001",
        "category": "planned",
        "reason": "Label head cleaning",
        "notes": "Synthetic event: scheduled cleaning of the labeling head.",
    },
    {
        "line_code": "LINE-02",
        "day": date(2026, 11, 29),
        "shift": "B",
        "hour": 18,
        "minute": 5,
        "duration": 25,
        "machine_code": None,
        "category": "unplanned",
        "reason": "Cooling-water flow investigation",
        "notes": "Synthetic site-level interruption associated with PUMP-001 in the Utilities Area.",
    },
]


REQUIRED_LINE_MACHINES = {
    "LINE-01": {
        "MOTOR-001",
        "PRESS-001",
        "ROBOT-001",
        "CNC-001",
    },
    "LINE-02": {
        "PACK-001",
        "LABEL-001",
    },
}

REQUIRED_UTILITY_MACHINES = {
    "COMP-001",
    "PUMP-001",
}


def make_timestamp(
    day: date,
    hour: int,
    minute: int = 0,
) -> datetime:
    return datetime.combine(
        day,
        time(hour, minute),
        tzinfo=UTC,
    )


def get_downtime_minutes_by_shift() -> dict:
    """Calculate downtime minutes for each line, date and shift."""

    totals = defaultdict(int)

    for event in DOWNTIME_EVENTS:
        key = (
            event["line_code"],
            event["day"],
            event["shift"],
        )
        totals[key] += event["duration"]

    return totals


def generate_run_quantities(
    line_code: str,
    day: date,
    shift_code: str,
    downtime_minutes: int,
) -> tuple[int, int, int]:
    """Produce deterministic but varied synthetic production quantities."""

    profile = LINE_PROFILES[line_code]

    target = profile["target_quantity"]

    seed = zlib.crc32(
        f"{line_code}|{day.isoformat()}|{shift_code}".encode()
    )

    rng = Random(seed)

    baseline_fraction = rng.uniform(0.94, 0.99)

    downtime_loss = (
        downtime_minutes * target / 480.0
    )

    total = int(
        round(
            target * baseline_fraction
            - downtime_loss
        )
    )

    total = max(1, min(target, total))

    reject_rate = rng.uniform(0.010, 0.022)

    rejected = max(
        1,
        int(round(total * reject_rate)),
    )

    good = total - rejected

    return total, good, rejected


async def seed_demo_production() -> None:
    # -----------------------------------------------------
    # 1. STRICT DEMO DATABASE GUARD
    # -----------------------------------------------------

    database_url = make_url(settings.database_url)

    if (
        settings.environment.strip().lower() != "demo"
        or database_url.database != "factorypulse_demo"
    ):
        raise SystemExit(
            "REFUSED: this script only runs against "
            "environment=demo and database=factorypulse_demo."
        )

    run_counts = {
        "created": 0,
        "existing": 0,
    }

    downtime_counts = {
        "created": 0,
        "existing": 0,
    }

    downtime_minutes = get_downtime_minutes_by_shift()

    async with AsyncSessionLocal() as db:
        try:
            # -------------------------------------------------
            # 2. LOAD REQUIRED PRODUCTION LINES
            # -------------------------------------------------

            result = await db.execute(
                select(ProductionLine).where(
                    ProductionLine.code.in_(
                        list(LINE_PROFILES)
                    )
                )
            )

            lines = {
                line.code: line
                for line in result.scalars().all()
            }

            if set(lines) != set(LINE_PROFILES):
                raise RuntimeError(
                    "Expected LINE-01 and LINE-02. "
                    f"Found: {sorted(lines)}"
                )

            line_ids = [
                line.id for line in lines.values()
            ]

            # -------------------------------------------------
            # 3. LOAD LINE MACHINES
            # -------------------------------------------------

            result = await db.execute(
                select(Machine).where(
                    Machine.production_line_id.in_(
                        line_ids
                    )
                )
            )

            machines = list(result.scalars().all())

            machines_by_code = {
                machine.code: machine
                for machine in machines
            }

            for line_code, expected_codes in REQUIRED_LINE_MACHINES.items():
                actual_codes = {
                    machine.code
                    for machine in machines
                    if machine.production_line_id
                    == lines[line_code].id
                }

                if actual_codes != expected_codes:
                    raise RuntimeError(
                        f"Unexpected machine inventory for {line_code}. "
                        f"Expected {sorted(expected_codes)}, "
                        f"found {sorted(actual_codes)}."
                    )

            # Verify utility equipment exists separately.
            result = await db.execute(
                select(Machine).where(
                    Machine.code.in_(
                        list(REQUIRED_UTILITY_MACHINES)
                    )
                )
            )

            utility_machines = {
                machine.code: machine
                for machine in result.scalars().all()
            }

            if set(utility_machines) != REQUIRED_UTILITY_MACHINES:
                raise RuntimeError(
                    "Expected COMP-001 and PUMP-001 "
                    "in the Utilities Area."
                )

            for machine in utility_machines.values():
                if machine.production_line_id is not None:
                    raise RuntimeError(
                        f"{machine.code} should not be assigned "
                        "to a production line."
                    )

            # -------------------------------------------------
            # 4. LOAD EXISTING PRODUCTION RUNS
            # -------------------------------------------------

            window_start = datetime.combine(
                DEMO_START_DATE,
                time.min,
                tzinfo=UTC,
            )

            window_end = datetime.combine(
                DEMO_START_DATE + timedelta(days=DEMO_DAYS),
                time.min,
                tzinfo=UTC,
            )

            result = await db.execute(
                select(ProductionRun).where(
                    ProductionRun.production_line_id.in_(
                        line_ids
                    ),
                    ProductionRun.started_at >= window_start,
                    ProductionRun.started_at < window_end,
                )
            )

            existing_runs = {}

            for run in result.scalars().all():
                key = (
                    run.production_line_id,
                    run.started_at,
                )

                if key in existing_runs:
                    raise RuntimeError(
                        f"Duplicate production run identity: {key}"
                    )

                existing_runs[key] = run

            runs_by_schedule = {}

            # -------------------------------------------------
            # 5. CREATE OR VERIFY 56 PRODUCTION RUNS
            # -------------------------------------------------

            for day_offset in range(DEMO_DAYS):
                day = DEMO_START_DATE + timedelta(
                    days=day_offset
                )

                for line_code, line in lines.items():
                    for shift_code, shift_times in SHIFTS.items():
                        start_clock, end_clock = shift_times

                        started_at = datetime.combine(
                            day,
                            start_clock,
                            tzinfo=UTC,
                        )

                        ended_at = datetime.combine(
                            day,
                            end_clock,
                            tzinfo=UTC,
                        )

                        schedule_key = (
                            line_code,
                            day,
                            shift_code,
                        )

                        lost_minutes = downtime_minutes.get(
                            schedule_key,
                            0,
                        )

                        total, good, rejected = (
                            generate_run_quantities(
                                line_code,
                                day,
                                shift_code,
                                lost_minutes,
                            )
                        )

                        profile = LINE_PROFILES[line_code]

                        run_data = ProductionRunCreate(
                            production_line_id=line.id,
                            started_at=started_at,
                            ended_at=ended_at,
                            status="completed",
                            target_quantity=profile[
                                "target_quantity"
                            ],
                            total_quantity=total,
                            good_quantity=good,
                            reject_quantity=rejected,
                            ideal_cycle_time_seconds=profile[
                                "ideal_cycle_time_seconds"
                            ],
                        )

                        run_key = (
                            line.id,
                            started_at,
                        )

                        existing = existing_runs.get(run_key)

                        if existing is not None:
                            expected = run_data.model_dump()

                            for field, expected_value in expected.items():
                                if getattr(existing, field) != expected_value:
                                    raise RuntimeError(
                                        f"Existing run differs from "
                                        f"the expected demo data: "
                                        f"{line_code}, {day}, "
                                        f"shift {shift_code}, field {field}."
                                    )

                            run = existing
                            run_counts["existing"] += 1

                        else:
                            run = await create_production_run(
                                db,
                                run_data,
                            )

                            existing_runs[run_key] = run
                            run_counts["created"] += 1

                        runs_by_schedule[schedule_key] = run

            print(
                f"Production runs created: {run_counts['created']}"
            )
            print(
                f"Existing production runs preserved: "
                f"{run_counts['existing']}"
            )

            # -------------------------------------------------
            # 6. LOAD EXISTING DOWNTIME EVENTS
            # -------------------------------------------------

            run_ids = [
                run.id
                for run in runs_by_schedule.values()
            ]

            result = await db.execute(
                select(DowntimeEvent).where(
                    DowntimeEvent.production_run_id.in_(
                        run_ids
                    )
                )
            )

            existing_events = {}

            for event in result.scalars().all():
                event_key = (
                    event.production_run_id,
                    event.started_at,
                    event.machine_id,
                )

                if event_key in existing_events:
                    raise RuntimeError(
                        f"Duplicate downtime identity: {event_key}"
                    )

                existing_events[event_key] = event

            # -------------------------------------------------
            # 7. CREATE OR VERIFY DOWNTIME EVENTS
            # -------------------------------------------------

            for event_spec in DOWNTIME_EVENTS:
                line_code = event_spec["line_code"]
                day = event_spec["day"]
                shift_code = event_spec["shift"]

                schedule_key = (
                    line_code,
                    day,
                    shift_code,
                )

                production_run = runs_by_schedule.get(
                    schedule_key
                )

                if production_run is None:
                    raise RuntimeError(
                        f"No production run found for "
                        f"{schedule_key}"
                    )

                started_at = make_timestamp(
                    day,
                    event_spec["hour"],
                    event_spec["minute"],
                )

                ended_at = started_at + timedelta(
                    minutes=event_spec["duration"]
                )

                machine_code = event_spec["machine_code"]

                if machine_code is None:
                    machine_id = None
                else:
                    machine = machines_by_code.get(
                        machine_code
                    )

                    if machine is None:
                        raise RuntimeError(
                            f"Machine not found: {machine_code}"
                        )

                    machine_id = machine.id

                event_data = DowntimeEventCreate(
                    production_run_id=production_run.id,
                    machine_id=machine_id,
                    category=event_spec["category"],
                    reason=event_spec["reason"],
                    started_at=started_at,
                    ended_at=ended_at,
                    notes=event_spec["notes"],
                )

                # Always apply the existing service validations.
                await validate_machine_for_production_run(
                    db,
                    production_run,
                    machine_id,
                )

                validate_downtime_timing(
                    production_run,
                    event_data,
                )

                # Confirm the event is also within its shift.
                shift_start, shift_end = SHIFTS[shift_code]

                run_start = datetime.combine(
                    day,
                    shift_start,
                    tzinfo=UTC,
                )

                run_end = datetime.combine(
                    day,
                    shift_end,
                    tzinfo=UTC,
                )

                if not (
                    run_start <= started_at
                    and ended_at <= run_end
                ):
                    raise RuntimeError(
                        f"Downtime falls outside shift {shift_code}: "
                        f"{event_spec['reason']}"
                    )

                event_key = (
                    production_run.id,
                    started_at,
                    machine_id,
                )

                existing = existing_events.get(event_key)

                if existing is not None:
                    expected = event_data.model_dump()

                    for field, expected_value in expected.items():
                        if getattr(existing, field) != expected_value:
                            raise RuntimeError(
                                f"Existing downtime event differs "
                                f"from expected data: "
                                f"{event_spec['reason']}, field {field}."
                            )

                    downtime_counts["existing"] += 1
                    continue

                event = await create_downtime_event(
                    db,
                    event_data,
                )

                existing_events[event_key] = event
                downtime_counts["created"] += 1

            # -------------------------------------------------
            # 8. SUMMARY
            # -------------------------------------------------

            print("\n----------------------------------")
            print("DEMO PRODUCTION SEED COMPLETED")
            print("----------------------------------")
            print("Production lines: 2")
            print("Operating shifts per day: 2")
            print(f"Historical days: {DEMO_DAYS}")
            print(
                "Expected production runs: "
                f"{DEMO_DAYS * len(LINE_PROFILES) * len(SHIFTS)}"
            )
            print(
                f"Production runs created: {run_counts['created']}"
            )
            print(
                f"Production runs already present: "
                f"{run_counts['existing']}"
            )
            print(
                f"Downtime events created: "
                f"{downtime_counts['created']}"
            )
            print(
                f"Downtime events already present: "
                f"{downtime_counts['existing']}"
            )
            print(
                "\nNOTICE: All production and downtime records "
                "are synthetic demonstration data."
            )

        except Exception:
            await db.rollback()
            raise


if __name__ == "__main__":
    asyncio.run(seed_demo_production())
