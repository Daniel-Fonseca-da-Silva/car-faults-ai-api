from typing import Protocol

from app.schemas.lookup import LookupRequest, LookupResponse
from app.schemas.maintenance import (
    MaintenanceExplainRequest,
    MaintenanceExplainResponse,
    MaintenanceTranslateRequest,
    MaintenanceTranslateResponse,
)
from app.schemas.translate import TranslateRequest, TranslateResponse
from app.services.retrieval.models import KnowledgeChunk


class ProviderError(Exception):
    """Raised when a provider fails to produce a valid lookup result."""


class AiLookupProvider(Protocol):
    name: str

    async def generate(
        self,
        request: LookupRequest,
        retrieved_chunks: list[KnowledgeChunk] | None = None,
    ) -> LookupResponse: ...
    async def translate(self, request: TranslateRequest) -> TranslateResponse: ...
    async def explain(
        self, request: MaintenanceExplainRequest
    ) -> MaintenanceExplainResponse: ...
    async def translate_maintenance(
        self, request: MaintenanceTranslateRequest
    ) -> MaintenanceTranslateResponse: ...
