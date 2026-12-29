
import asyncio

from sqlalchemy import select
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.area import Area
from app.models.machine import Machine
from app.models.production_line import ProductionLine
from app.models.sensor import Sensor
from app.models.sensor_ai_config import SensorAIConfig
from app.models.site import Site
from app.schemas.sensor_ai_config import SensorAIConfigCreate


# Additional areas. The production area already exists.
ADDITIONAL_AREAS = [
    {
        "code": "PACK-AREA-01",
        "name": "Packaging Area",
        "description": "Packaging, labeling and product preparation.",
    },
    {
        "code": "UTIL-AREA-01",
        "name": "Utilities Area",
        "description": "Compressed air and industrial water utilities.",
    },
]


# Additional production line.
ADDITIONAL_LINES = [
    {
        "code": "LINE-02",
        "name": "Packaging Line 2",
        "area_code": "PACK-AREA-01",
        "description": "Automated packaging and labeling operations.",
    },
]


# Machine definitions and their sensors.
MACHINES = [
    {
        "code": "MOTOR-001",
        "name": "Main Conveyor Drive Motor",
        "area_code": "PROD-AREA-01",
        "line_code": "LINE-01",
        "location": "Production Area - Line 1",
        "sensors": [
            ("Motor Temperature", "temp", "°C"),
            ("Motor Vibration", "vibration", "mm/s"),
            ("Motor Electrical Current", "current", "A"),
        ],
    },
    {
        "code": "PRESS-001",
        "name": "Hydraulic Press",
        "area_code": "PROD-AREA-01",
        "line_code": "LINE-01",
        "location": "Production Area - Line 1",
        "sensors": [
            ("Hydraulic Oil Temperature", "temp", "°C"),
            ("Hydraulic Pressure", "pressure", "bar"),
            ("Press Vibration", "vibration", "mm/s"),
        ],
    },
    {
        "code": "ROBOT-001",
        "name": "Robotic Welding Cell",
        "area_code": "PROD-AREA-01",
        "line_code": "LINE-01",
        "location": "Production Area - Line 1",
        "sensors": [
            ("Robot Motor Temperature", "temp", "°C"),
            ("Robot Electrical Current", "current", "A"),
            ("Robot Vibration", "vibration", "mm/s"),
        ],
    },
    {
        "code": "CNC-001",
        "name": "CNC Machining Center",
        "area_code": "PROD-AREA-01",
        "line_code": "LINE-01",
        "location": "Production Area - Line 1",
        "sensors": [
            ("Spindle Temperature", "temp", "°C"),
            ("Spindle Vibration", "vibration", "mm/s"),
            ("Spindle Speed", "rpm", "rpm"),
        ],
    },
    {
        "code": "PACK-001",
        "name": "Packaging Conveyor",
        "area_code": "PACK-AREA-01",
        "line_code": "LINE-02",
        "location": "Packaging Area - Line 2",
        "sensors": [
            ("Packaging Motor Temperature", "temp", "°C"),
            ("Packaging Conveyor Vibration", "vibration", "mm/s"),
            ("Packaging Motor Current", "current", "A"),
        ],
    },
    {
        "code": "LABEL-001",
        "name": "Automatic Labeling Machine",
        "area_code": "PACK-AREA-01",
        "line_code": "LINE-02",
        "location": "Packaging Area - Line 2",
        "sensors": [
            ("Labeler Motor Temperature", "temp", "°C"),
            ("Labeler Motor Current", "current", "A"),
            ("Labeling Line Speed", "speed", "m/min"),
        ],
    },
    {
        "code": "COMP-001",
        "name": "Industrial Air Compressor",
        "area_code": "UTIL-AREA-01",
        "line_code": None,
        "location": "Utilities Area",
        "sensors": [
            ("Compressor Discharge Temperature", "temp", "°C"),
            ("Compressed Air Pressure", "pressure", "bar"),
            ("Compressor Vibration", "vibration", "mm/s"),
        ],
    },
    {
        "code": "PUMP-001",
        "name": "Cooling Water Pump",
        "area_code": "UTIL-AREA-01",
        "line_code": None,
        "location": "Utilities Area",
        "sensors": [
            ("Pump Motor Temperature", "temp", "°C"),
            ("Cooling Water Pressure", "pressure", "bar"),
            ("Cooling Water Flow Rate", "flow", "m3/h"),
        ],
    },
]


async def get_existing_area(db, code):
    result = await db.execute(
        select(Area).where(Area.code == code)
    )
    return result.scalar_one_or_none()


async def get_or_create_area(db, site_id, data):
    area = await get_existing_area(db, data["code"])

    if area is not None:
        if area.site_id != site_id:
            raise RuntimeError(
                f"Area {data['code']} belongs to another site."
            )
        return area, False

    area = Area(
        site_id=site_id,
        name=data["name"],
        code=data["code"],
        description=data["description"],
    )

    db.add(area)
    await db.flush()

    return area, True


async def get_or_create_line(db, area_id, data):
    result = await db.execute(
        select(ProductionLine).where(
            ProductionLine.code == data["code"]
        )
    )
    line = result.scalar_one_or_none()

    if line is not None:
        if line.area_id != area_id:
            raise RuntimeError(
                f"Production line {data['code']} "
                "belongs to another area."
            )
        return line, False

    line = ProductionLine(
        area_id=area_id,
        name=data["name"],
        code=data["code"],
        description=data["description"],
    )

    db.add(line)
    await db.flush()

    return line, True


async def get_or_create_machine(db, area, line, data):
    result = await db.execute(
        select(Machine).where(
            Machine.code == data["code"]
        )
    )
    machine = result.scalar_one_or_none()

    expected_line_id = line.id if line is not None else None

    if machine is not None:
        if (
            machine.area_id != area.id
            or machine.production_line_id != expected_line_id
            or machine.name != data["name"]
        ):
            raise RuntimeError(
                f"Machine {data['code']} already exists "
                "with different details or hierarchy. "
                "It was not modified."
            )

        return machine, False

    machine = Machine(
        area_id=area.id,
        production_line_id=expected_line_id,
        name=data["name"],
        code=data["code"],
        location=data["location"],
        status="active",
    )

    db.add(machine)
    await db.flush()

    return machine, True


async def get_or_create_sensor(db, machine, sensor_data):
    name, sensor_type, unit = sensor_data

    result = await db.execute(
        select(Sensor).where(
            Sensor.machine_id == machine.id,
            Sensor.name == name,
        )
    )

    matches = list(result.scalars().all())

    if len(matches) > 1:
        raise RuntimeError(
            f"Duplicate sensor records found: "
            f"{machine.code} / {name}"
        )

    if matches:
        sensor = matches[0]

        if (
            sensor.sensor_type != sensor_type
            or sensor.unit != unit
        ):
            raise RuntimeError(
                f"Sensor {name} on {machine.code} "
                "has a different type or unit. "
                "It was not modified."
            )

        return sensor, False

    sensor = Sensor(
        machine_id=machine.id,
        name=name,
        sensor_type=sensor_type,
        unit=unit,
        status="active",
    )

    db.add(sensor)
    await db.flush()

    return sensor, True


async def ensure_sensor_ai_config(db, sensor):
    result = await db.execute(
        select(SensorAIConfig).where(
            SensorAIConfig.sensor_id == sensor.id
        )
    )

    config = result.scalar_one_or_none()

    if config is not None:
        return False

    # Use the validated defaults from the application's schema.
    config_data = SensorAIConfigCreate().model_dump()

    config = SensorAIConfig(
        sensor_id=sensor.id,
        **config_data,
    )

    db.add(config)
    await db.flush()

    return True


async def seed_demo_assets():
    database_url = make_url(settings.database_url)

    # Strict safety guard.
    if (
        settings.environment.strip().lower() != "demo"
        or database_url.database != "factorypulse_demo"
    ):
        raise SystemExit(
            "REFUSED: this script only runs against "
            "environment=demo and database=factorypulse_demo."
        )

    counts = {
        "areas": 0,
        "production_lines": 0,
        "machines": 0,
        "sensors": 0,
        "ai_configs": 0,
    }

    async with AsyncSessionLocal() as db:
        try:
            # Find the existing factory site.
            result = await db.execute(
                select(Site).where(
                    Site.code == "TNG-FACTORY"
                )
            )
            site = result.scalar_one_or_none()

            if site is None:
                raise RuntimeError(
                    "TNG-FACTORY does not exist. "
                    "Run seed_industrial_hierarchy first."
                )

            # Reuse the existing production area.
            production_area = await get_existing_area(
                db,
                "PROD-AREA-01",
            )

            if (
                production_area is None
                or production_area.site_id != site.id
            ):
                raise RuntimeError(
                    "Expected production area PROD-AREA-01 "
                    "was not found under TNG-FACTORY."
                )

            # Reuse the existing production line.
            result = await db.execute(
                select(ProductionLine).where(
                    ProductionLine.code == "LINE-01"
                )
            )
            production_line = result.scalar_one_or_none()

            if (
                production_line is None
                or production_line.area_id != production_area.id
            ):
                raise RuntimeError(
                    "Expected LINE-01 was not found "
                    "under PROD-AREA-01."
                )

            areas = {
                "PROD-AREA-01": production_area,
            }

            # Create additional areas.
            for area_data in ADDITIONAL_AREAS:
                area, created = await get_or_create_area(
                    db,
                    site.id,
                    area_data,
                )
                areas[area_data["code"]] = area

                if created:
                    counts["areas"] += 1

            lines = {
                "LINE-01": production_line,
            }

            # Create additional production lines.
            for line_data in ADDITIONAL_LINES:
                parent_area = areas[line_data["area_code"]]

                line, created = await get_or_create_line(
                    db,
                    parent_area.id,
                    line_data,
                )
                lines[line_data["code"]] = line

                if created:
                    counts["production_lines"] += 1

            # Create machines, sensors and AI configurations.
            for machine_data in MACHINES:
                area = areas[machine_data["area_code"]]

                line_code = machine_data["line_code"]
                line = lines[line_code] if line_code else None

                if line is not None and line.area_id != area.id:
                    raise RuntimeError(
                        f"Machine {machine_data['code']} "
                        "has an inconsistent production line."
                    )

                machine, created = await get_or_create_machine(
                    db,
                    area,
                    line,
                    machine_data,
                )

                if created:
                    counts["machines"] += 1

                print(
                    f"Machine: {machine.code} "
                    f"-> {machine.area_id}"
                )

                for sensor_data in machine_data["sensors"]:
                    sensor, sensor_created = (
                        await get_or_create_sensor(
                            db,
                            machine,
                            sensor_data,
                        )
                    )

                    if sensor_created:
                        counts["sensors"] += 1

                    config_created = await ensure_sensor_ai_config(
                        db,
                        sensor,
                    )

                    if config_created:
                        counts["ai_configs"] += 1

            # Commit everything together.
            await db.commit()

        except Exception:
            await db.rollback()
            raise

    print("\nDemo asset seeding completed successfully.")
    print(f"Areas created: {counts['areas']}")
    print(
        "Production lines created: "
        f"{counts['production_lines']}"
    )
    print(f"Machines created: {counts['machines']}")
    print(f"Sensors created: {counts['sensors']}")
    print(f"AI configurations created: {counts['ai_configs']}")


if __name__ == "__main__":
    asyncio.run(seed_demo_assets())
