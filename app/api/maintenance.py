from fastapi import APIRouter, Depends, Request

from app.api.dependencies import get_maintenance_service
from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.core.security import verify_api_key
from app.schemas.maintenance import (
    MaintenanceExplainRequest,
    MaintenanceExplainResponse,
    MaintenanceTranslateRequest,
    MaintenanceTranslateResponse,
)
from app.services.maintenance_service import MaintenanceService

router = APIRouter(tags=["maintenance"])


@router.post(
    "/maintenance/explain",
    response_model=MaintenanceExplainResponse,
    dependencies=[Depends(verify_api_key)],
)
@limiter.limit(get_settings().RATE_LIMIT)
async def explain_maintenance(
    request: Request,
    payload: MaintenanceExplainRequest,
    service: MaintenanceService = Depends(get_maintenance_service),
) -> MaintenanceExplainResponse:
    """Short notes for computed maintenance states. Input is validated strictly."""
    return await service.explain(payload)


@router.post(
    "/maintenance/translate",
    response_model=MaintenanceTranslateResponse,
    dependencies=[Depends(verify_api_key)],
)
@limiter.limit(get_settings().RATE_LIMIT)
async def translate_maintenance(
    request: Request,
    payload: MaintenanceTranslateRequest,
    service: MaintenanceService = Depends(get_maintenance_service),
) -> MaintenanceTranslateResponse:
    """Translates saved explanation texts. Separate from known-issues translate."""
    return await service.translate(payload)
