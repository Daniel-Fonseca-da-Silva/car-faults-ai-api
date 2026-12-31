import pytest
from fastapi import HTTPException

from app.schemas.maintenance import (
    MaintenanceExplainRequest,
    MaintenanceTranslateRequest,
)
from app.services.maintenance_service import MaintenanceService
from app.services.providers.base import ProviderError
from app.services.providers.chain import AllProvidersFailedError, ProviderChain

EXPLAIN_PAYLOAD = {
    "language": "pt-BR",
    "vehicle": {"brand": "Volkswagen", "model": "Polo", "year": 2001, "engine": "1.0"},
    "currentKm": 155000,
    "purchaseDate": "2010-03-15",
    "items": [
        {"component": "timing-belt", "serviceDate": "2024-06-01", "serviceKm": 100000},
    ],
}

TRANSLATE_PAYLOAD = {
    "sourceLanguage": "pt-PT",
    "targetLanguage": "pt-BR",
    "items": [{"component": "timing-belt", "text": "Por volta de 150 mil km."}],
}

UPSTREAM_MESSAGE = "upstream returned 500 with internal trace id abc-123"


class FailingProvider:
    """Stands in for an external AI provider that always fails."""

    name = "failing"

    async def explain(self, request):
        raise ProviderError(UPSTREAM_MESSAGE)

    async def translate_maintenance(self, request):
        raise ProviderError(UPSTREAM_MESSAGE)


def _service_with_failing_provider() -> MaintenanceService:
    return MaintenanceService(ProviderChain([FailingProvider()], log_metrics=False))


async def test_explain_maps_all_providers_failed_to_503():
    service = _service_with_failing_provider()
    request = MaintenanceExplainRequest(**EXPLAIN_PAYLOAD)

    with pytest.raises(HTTPException) as exc_info:
        await service.explain(request)

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == "AI provider unavailable"
    assert isinstance(exc_info.value.__cause__, AllProvidersFailedError)


async def test_explain_does_not_leak_provider_error_message_to_client():
    service = _service_with_failing_provider()
    request = MaintenanceExplainRequest(**EXPLAIN_PAYLOAD)

    with pytest.raises(HTTPException) as exc_info:
        await service.explain(request)

    assert UPSTREAM_MESSAGE not in str(exc_info.value.detail)


async def test_explain_with_no_providers_configured_maps_to_503():
    service = MaintenanceService(ProviderChain([], log_metrics=False))
    request = MaintenanceExplainRequest(**EXPLAIN_PAYLOAD)

    with pytest.raises(HTTPException) as exc_info:
        await service.explain(request)

    assert exc_info.value.status_code == 503
    assert isinstance(exc_info.value.__cause__, AllProvidersFailedError)


async def test_translate_maps_all_providers_failed_to_503():
    service = _service_with_failing_provider()
    request = MaintenanceTranslateRequest(**TRANSLATE_PAYLOAD)

    with pytest.raises(HTTPException) as exc_info:
        await service.translate(request)

    assert exc_info.value.status_code == 503
    assert exc_info.value.detail == "AI provider unavailable"
    assert UPSTREAM_MESSAGE not in str(exc_info.value.detail)
    assert isinstance(exc_info.value.__cause__, AllProvidersFailedError)


async def test_translate_with_no_providers_configured_maps_to_503():
    service = MaintenanceService(ProviderChain([], log_metrics=False))
    request = MaintenanceTranslateRequest(**TRANSLATE_PAYLOAD)

    with pytest.raises(HTTPException) as exc_info:
        await service.translate(request)

    assert exc_info.value.status_code == 503
    assert isinstance(exc_info.value.__cause__, AllProvidersFailedError)
