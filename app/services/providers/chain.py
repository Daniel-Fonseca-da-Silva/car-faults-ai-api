import logging
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from app.schemas.lookup import LookupRequest, LookupResponse
from app.schemas.maintenance import (
    MaintenanceExplainRequest,
    MaintenanceExplainResponse,
    MaintenanceTranslateRequest,
    MaintenanceTranslateResponse,
)
from app.schemas.translate import TranslateRequest, TranslateResponse
from app.services.providers.base import AiLookupProvider, ProviderError
from app.services.response_quality import (
    enforce_lookup_quality,
    enforce_maintenance_quality,
    enforce_maintenance_translate_quality,
    enforce_translate_quality,
)
from app.services.retrieval.models import KnowledgeChunk

logger = logging.getLogger(__name__)

T = TypeVar("T")

# Receives phase events while a lookup runs, e.g. {"phase": "provider",
# "attempt": 1, "attempts": 3}. Only real work is reported.
ProgressCallback = Callable[[dict[str, Any]], None]


class AllProvidersFailedError(Exception):
    """Raised when every provider in the chain has failed."""


class ProviderChain:
    def __init__(
        self, providers: list[AiLookupProvider], *, log_metrics: bool = True
    ) -> None:
        self._providers = providers
        self._log_metrics = log_metrics

    async def generate(
        self,
        request: LookupRequest,
        retrieved_chunks: list[KnowledgeChunk] | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> LookupResponse:
        result = await self._run(
            "ai_lookup",
            lambda provider: provider.generate(request, retrieved_chunks),
            enforce_lookup_quality,
            on_progress,
        )
        if on_progress is not None:
            on_progress({"phase": "validated", "issues": len(result.knownIssues)})
        return result

    async def translate(
        self,
        request: TranslateRequest,
        on_progress: ProgressCallback | None = None,
    ) -> TranslateResponse:
        result = await self._run(
            "ai_translate",
            lambda provider: provider.translate(request),
            enforce_translate_quality,
            on_progress,
        )
        if on_progress is not None:
            on_progress({"phase": "translated", "issues": len(result.knownIssues)})
        return result

    async def translate_maintenance(
        self,
        request: MaintenanceTranslateRequest,
        on_progress: ProgressCallback | None = None,
    ) -> MaintenanceTranslateResponse:
        return await self._run(
            "ai_maintenance_translate",
            lambda provider: provider.translate_maintenance(request),
            lambda response: enforce_maintenance_translate_quality(request, response),
            on_progress,
        )

    async def explain(
        self,
        request: MaintenanceExplainRequest,
        on_progress: ProgressCallback | None = None,
    ) -> MaintenanceExplainResponse:
        return await self._run(
            "ai_maintenance",
            lambda provider: provider.explain(request),
            lambda response: enforce_maintenance_quality(request, response),
            on_progress,
        )

    async def _run(
        self,
        operation: str,
        call: Callable[[AiLookupProvider], Awaitable[T]],
        validate: Callable[[T], None],
        on_progress: ProgressCallback | None = None,
    ) -> T:
        last_error: Exception | None = None
        attempts = len(self._providers)
        for index, provider in enumerate(self._providers, start=1):
            if on_progress is not None:
                on_progress(
                    {
                        "phase": "provider",
                        "attempt": index,
                        "attempts": attempts,
                        "provider": provider.name,
                    }
                )
            try:
                result = await call(provider)
                if on_progress is not None:
                    on_progress({"phase": "validate"})
                validate(result)
            except ProviderError as exc:
                logger.warning(
                    "%s_provider_failed provider=%s error=%s",
                    operation,
                    provider.name,
                    exc,
                )
                last_error = exc
                continue

            self._log_success(operation, provider)
            return result
        raise AllProvidersFailedError(
            str(last_error) if last_error else "no AI provider configured"
        )

    def _log_success(self, operation: str, provider: AiLookupProvider) -> None:
        metrics = getattr(provider, "last_metrics", None) if self._log_metrics else None
        if metrics is None:
            logger.info("%s_succeeded provider=%s", operation, provider.name)
            return
        logger.info(
            "%s_succeeded provider=%s latency_ms=%s tokens_in=%s tokens_out=%s",
            operation,
            provider.name,
            metrics.latency_ms,
            metrics.tokens_in,
            metrics.tokens_out,
        )
