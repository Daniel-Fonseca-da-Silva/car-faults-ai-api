from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.api.dependencies import get_lookup_service
from app.api.streaming import stream_operation
from app.core.config import get_settings
from app.core.rate_limit import limiter
from app.core.security import verify_api_key
from app.schemas.lookup import LookupRequest, LookupResponse
from app.services.lookup_service import LookupService

router = APIRouter(tags=["lookup"])


@router.post(
    "/lookup",
    response_model=LookupResponse,
    dependencies=[Depends(verify_api_key)],
)
@limiter.limit(get_settings().RATE_LIMIT)
async def lookup(
    request: Request,
    payload: LookupRequest,
    service: LookupService = Depends(get_lookup_service),
) -> LookupResponse:
    return await service.lookup(payload)


@router.post(
    "/lookup/stream",
    dependencies=[Depends(verify_api_key)],
)
@limiter.limit(get_settings().RATE_LIMIT)
async def lookup_stream(
    request: Request,
    payload: LookupRequest,
    service: LookupService = Depends(get_lookup_service),
) -> StreamingResponse:
    """Same lookup as POST /lookup, streamed as server-sent events."""
    return stream_operation(lambda emit: service.lookup(payload, on_progress=emit))
