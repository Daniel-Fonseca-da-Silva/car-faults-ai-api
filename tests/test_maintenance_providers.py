import json
from unittest.mock import AsyncMock, patch

import pytest

from app.core.config import get_settings
from app.schemas.maintenance import MaintenanceExplainRequest
from app.services.providers.base import ProviderError
from app.services.providers.gemini import GeminiProvider
from app.services.providers.groq import GroqProvider

REQUEST = MaintenanceExplainRequest(
    language="pt-BR",
    vehicle={"brand": "Volkswagen", "model": "Polo", "year": 2001, "engine": "1.0"},
    items=[
        {
            "component": "timing-belt",
            "serviceDate": "2019-06-01",
            "serviceKm": 60000,
        }
    ],
    currentKm=130000,
    purchaseDate=None,
)

VALID_RESULT = {
    "explanations": [
        {
            "component": "timing-belt",
            "text": "Passou do intervalo. Verifique.",
            "condition": "critical",
            "wearPercent": 100,
        }
    ]
}


class FakeResponse:
    def __init__(self, status_code: int, json_data=None, text: str = ""):
        self.status_code = status_code
        self._json_data = json_data
        self.text = text

    def json(self):
        return self._json_data


def _settings(**overrides):
    return get_settings().model_copy(update=overrides)


async def test_gemini_explain_parses_response():
    provider = GeminiProvider(_settings(GEMINI_API_KEY="key"))
    fake = FakeResponse(
        200,
        {"candidates": [{"content": {"parts": [{"text": json.dumps(VALID_RESULT)}]}}]},
    )

    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=fake)):
        result = await provider.explain(REQUEST)

    assert result.explanations[0].component == "timing-belt"


async def test_gemini_explain_without_key_raises():
    provider = GeminiProvider(_settings(GEMINI_API_KEY=None), api_key=None)

    with pytest.raises(ProviderError):
        await provider.explain(REQUEST)


async def test_gemini_explain_invalid_json_raises():
    provider = GeminiProvider(_settings(GEMINI_API_KEY="key"))
    fake = FakeResponse(
        200,
        {"candidates": [{"content": {"parts": [{"text": "não é json"}]}}]},
    )

    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=fake)):
        with pytest.raises(ProviderError):
            await provider.explain(REQUEST)


async def test_groq_explain_parses_response():
    provider = GroqProvider(
        _settings(GROQ_API_KEY="key", GROQ_MODEL="model", AI_RESPONSE_FORMAT_JSON=True)
    )
    fake = FakeResponse(
        200,
        {
            "choices": [{"message": {"content": json.dumps(VALID_RESULT)}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 20},
        },
    )

    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=fake)):
        result = await provider.explain(REQUEST)

    assert result.explanations[0].text == "Passou do intervalo. Verifique."


async def test_groq_explain_extra_field_in_response_raises():
    provider = GroqProvider(
        _settings(GROQ_API_KEY="key", GROQ_MODEL="model", AI_RESPONSE_FORMAT_JSON=True)
    )
    bad = {**VALID_RESULT, "userId": "u-1"}
    fake = FakeResponse(200, {"choices": [{"message": {"content": json.dumps(bad)}}]})

    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=fake)):
        with pytest.raises(ProviderError):
            await provider.explain(REQUEST)
