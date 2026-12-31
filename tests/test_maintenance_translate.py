import pytest
from pydantic import ValidationError

from app.prompts.loader import (
    build_maintenance_translate_user_prompt,
    load_maintenance_translate_system_prompt,
)
from app.schemas.maintenance import (
    MaintenanceTranslateRequest,
    MaintenanceTranslateResponse,
)
from app.services.providers.base import ProviderError
from app.services.providers.chain import ProviderChain
from app.services.providers.stub import StubProvider
from app.services.response_quality import enforce_maintenance_translate_quality

VALID_PAYLOAD = {
    "sourceLanguage": "pt-PT",
    "targetLanguage": "pt-BR",
    "items": [
        {"component": "timing-belt", "text": "Por volta de 150 mil km."},
        {"component": "engine-oil", "text": "Troque o óleo em breve."},
    ],
}


def test_valid_translate_payload_is_accepted():
    request = MaintenanceTranslateRequest(**VALID_PAYLOAD)

    assert len(request.items) == 2


@pytest.mark.parametrize("extra_field", ["vehicle", "userId", "currentKm", "notes"])
def test_translate_rejects_vehicle_or_identifying_fields(extra_field):
    with pytest.raises(ValidationError):
        MaintenanceTranslateRequest(**{**VALID_PAYLOAD, extra_field: "x"})


def test_translate_rejects_unknown_component():
    payload = {
        **VALID_PAYLOAD,
        "items": [{"component": "gearbox", "text": "x"}],
    }

    with pytest.raises(ValidationError):
        MaintenanceTranslateRequest(**payload)


def test_translate_rejects_empty_items():
    with pytest.raises(ValidationError):
        MaintenanceTranslateRequest(**{**VALID_PAYLOAD, "items": []})


def test_quality_accepts_one_translation_per_component_and_strips_text():
    request = MaintenanceTranslateRequest(**VALID_PAYLOAD)
    response = MaintenanceTranslateResponse(
        translations=[
            {"component": "engine-oil", "text": "  Troque o óleo logo.  "},
            {"component": "timing-belt", "text": "Cerca de 150 mil km."},
        ]
    )

    enforce_maintenance_translate_quality(request, response)

    assert response.translations[0].text == "Troque o óleo logo."


def test_quality_rejects_missing_component():
    request = MaintenanceTranslateRequest(**VALID_PAYLOAD)
    response = MaintenanceTranslateResponse(
        translations=[{"component": "timing-belt", "text": "x"}]
    )

    with pytest.raises(ProviderError):
        enforce_maintenance_translate_quality(request, response)


def test_quality_rejects_extra_component():
    request = MaintenanceTranslateRequest(**VALID_PAYLOAD)
    response = MaintenanceTranslateResponse(
        translations=[
            {"component": "timing-belt", "text": "x"},
            {"component": "engine-oil", "text": "y"},
            {"component": "front-brakes", "text": "z"},
        ]
    )

    with pytest.raises(ProviderError):
        enforce_maintenance_translate_quality(request, response)


def test_quality_rejects_blank_text():
    request = MaintenanceTranslateRequest(**VALID_PAYLOAD)
    response = MaintenanceTranslateResponse(
        translations=[
            {"component": "timing-belt", "text": "   "},
            {"component": "engine-oil", "text": "y"},
        ]
    )

    with pytest.raises(ProviderError):
        enforce_maintenance_translate_quality(request, response)


async def test_stub_chain_translates_one_text_per_item():
    request = MaintenanceTranslateRequest(**VALID_PAYLOAD)
    chain = ProviderChain([StubProvider()], log_metrics=False)

    response = await chain.translate_maintenance(request)

    assert [entry.component for entry in response.translations] == [
        "timing-belt",
        "engine-oil",
    ]
    assert response.translations[0].text.startswith("[pt-BR] ")


def test_translate_prompt_is_separate_from_known_issues_prompt():
    system_prompt = load_maintenance_translate_system_prompt()
    user_prompt = build_maintenance_translate_user_prompt(
        MaintenanceTranslateRequest(**VALID_PAYLOAD)
    )

    assert "<<<MAINTENANCE_DATA>>>" in user_prompt
    assert "knownIssues" not in system_prompt
    assert "approximate values" in system_prompt


async def test_translate_endpoint_requires_api_key(async_client):
    response = await async_client.post("/maintenance/translate", json=VALID_PAYLOAD)

    assert response.status_code == 401


async def test_translate_endpoint_returns_translations_with_stub(
    async_client, auth_headers
):
    response = await async_client.post(
        "/maintenance/translate",
        json=VALID_PAYLOAD,
        headers=auth_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert [entry["component"] for entry in body["translations"]] == [
        "timing-belt",
        "engine-oil",
    ]
