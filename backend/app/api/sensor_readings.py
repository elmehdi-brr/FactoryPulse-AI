from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import require_roles
from app.core.rbac import ALL_ROLES, READING_WRITE_ROLES
from app.db.session import get_db
from app.models.user import User
from app.schemas.sensor_reading import SensorReadingCreate, SensorReadingResponse
from app.schemas.ai_processing_state import (
    AIProcessingStateResponse,
)
from app.services.sensor_reading_service import (
    create_sensor_reading,
    get_readings_by_sensor,
    get_sensor_reading_by_id,
    get_sensor_readings,
)
from app.services.sensor_service import get_sensor_by_id
from app.services.ai_automation_service import process_sensor_reading
from app.services.ai_processing_state_service import (
    get_ai_processing_states_by_reading,
)


router = APIRouter(
    tags=["Sensor Readings"],
)


@router.post(
    "/sensor-readings",
    response_model=SensorReadingResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_sensor_reading_endpoint(
    reading_data: SensorReadingCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*READING_WRITE_ROLES)),
) -> SensorReadingResponse:
    sensor = await get_sensor_by_id(
        db,
        reading_data.sensor_id,
    )

    if sensor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sensor not found",
        )

    if sensor.status.strip().lower() == "inactive":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Sensor is inactive and cannot accept new readings",
        )

    reading = await create_sensor_reading(
        db,
        reading_data,
    )

    await process_sensor_reading(
        db,
        reading,
    )

    return reading


@router.get(
    "/sensor-readings",
    response_model=list[SensorReadingResponse],
)
async def get_sensor_readings_endpoint(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_ROLES)),
) -> list[SensorReadingResponse]:
    return await get_sensor_readings(db)


@router.get(
    "/sensor-readings/{reading_id}/ai-processing-states",
    response_model=list[AIProcessingStateResponse],
)
async def get_sensor_reading_ai_processing_states_endpoint(
    reading_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(
        require_roles(*ALL_ROLES)
    ),
) -> list[AIProcessingStateResponse]:
    reading = await get_sensor_reading_by_id(
        db,
        reading_id,
    )

    if reading is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sensor reading not found",
        )

    return await get_ai_processing_states_by_reading(
        db,
        reading_id,
    )


@router.get(
    "/sensor-readings/{reading_id}",
    response_model=SensorReadingResponse,
)
async def get_sensor_reading_endpoint(
    reading_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_ROLES)),
) -> SensorReadingResponse:
    reading = await get_sensor_reading_by_id(db, reading_id)

    if reading is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sensor reading not found",
        )

    return reading


@router.get(
    "/sensors/{sensor_id}/readings",
    response_model=list[SensorReadingResponse],
)
async def get_sensor_readings_by_sensor_endpoint(
    sensor_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_roles(*ALL_ROLES)),
) -> list[SensorReadingResponse]:
    sensor = await get_sensor_by_id(db, sensor_id)

    if sensor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Sensor not found",
        )

    return await get_readings_by_sensor(db, sensor_id)