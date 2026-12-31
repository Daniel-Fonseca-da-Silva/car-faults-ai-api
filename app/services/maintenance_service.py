from fastapi import HTTPException, status

from app.schemas.maintenance import (
    MaintenanceExplainRequest,
    MaintenanceExplainResponse,
    MaintenanceTranslateRequest,
    MaintenanceTranslateResponse,
)
from app.services.providers.chain import (
    AllProvidersFailedError,
    ProgressCallback,
    ProviderChain,
)


class MaintenanceService:
    """Explains computed maintenance states. Never decides intervals itself."""

    def __init__(self, chain: ProviderChain) -> None:
        self._chain = chain

    async def explain(
        self,
        request: MaintenanceExplainRequest,
        on_progress: ProgressCallback | None = None,
    ) -> MaintenanceExplainResponse:
        try:
            return await self._chain.explain(request, on_progress=on_progress)
        except AllProvidersFailedError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="AI provider unavailable",
            ) from exc

    async def translate(
        self,
        request: MaintenanceTranslateRequest,
        on_progress: ProgressCallback | None = None,
    ) -> MaintenanceTranslateResponse:
        """Translates existing explanation texts. Never adds information."""
        try:
            return await self._chain.translate_maintenance(
                request, on_progress=on_progress
            )
        except AllProvidersFailedError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="AI provider unavailable",
            ) from exc
