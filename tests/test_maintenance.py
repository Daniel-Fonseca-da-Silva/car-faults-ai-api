import pytest
from pydantic import ValidationError

from app.schemas.maintenance import (
    MaintenanceExplainRequest,
    MaintenanceExplainResponse,
    MaintenanceExplanation,
)
from app.services.providers.base import ProviderError
from app.services.providers.chain import ProviderChain
from app.services.providers.stub import StubProvider
from app.services.response_quality import enforce_maintenance_quality

VALID_PAYLOAD = {
    "language": "pt-BR",
    "vehicle": {"brand": "Volkswagen", "model": "Polo", "year": 2001, "engine": "1.0"},
    "currentKm": 155000,
    "purchaseDate": "2010-03-15",
    "items": [
        {
            "component": "timing-belt",
            "serviceDate": "2024-06-01",
            "serviceKm": 100000,
        },
        {
            "component": "engine-oil",
            "serviceDate": "2025-01-10",
            "serviceKm": 140000,
        },
    ],
}


def test_valid_payload_is_accepted():
    request = MaintenanceExplainRequest(**VALID_PAYLOAD)

    assert len(request.items) == 2


@pytest.mark.parametrize(
    "extra_field",
    ["userId", "userVehicleId", "plate", "name", "email", "notes"],
)
def test_identifying_fields_are_rejected_at_top_level(extra_field):
    payload = {**VALID_PAYLOAD, extra_field: "x"}

    with pytest.raises(ValidationError):
        MaintenanceExplainRequest(**payload)


def test_identifying_fields_are_rejected_inside_items():
    payload = {**VALID_PAYLOAD}
    payload["items"] = [{**VALID_PAYLOAD["items"][0], "userVehicleId": "abc"}]

    with pytest.raises(ValidationError):
        MaintenanceExplainRequest(**payload)


def test_vehicle_rejects_extra_fields():
    payload = {**VALID_PAYLOAD, "vehicle": {**VALID_PAYLOAD["vehicle"], "plate": "ABC"}}

    with pytest.raises(ValidationError):
        MaintenanceExplainRequest(**payload)


def test_unknown_component_is_rejected():
    payload = {**VALID_PAYLOAD}
    payload["items"] = [{**VALID_PAYLOAD["items"][0], "component": "gearbox"}]

    with pytest.raises(ValidationError):
        MaintenanceExplainRequest(**payload)


def test_computed_state_fields_are_rejected():
    payload = {**VALID_PAYLOAD}
    payload["items"] = [{**VALID_PAYLOAD["items"][0], "state": "overdue"}]

    with pytest.raises(ValidationError):
        MaintenanceExplainRequest(**payload)


def test_empty_items_are_rejected():
    with pytest.raises(ValidationError):
        MaintenanceExplainRequest(**{**VALID_PAYLOAD, "items": []})


def test_quality_accepts_one_explanation_per_component():
    request = MaintenanceExplainRequest(**VALID_PAYLOAD)
    response = MaintenanceExplainResponse(
        explanations=[
            MaintenanceExplanation(
                component="engine-oil",
                text=" Verifique. ",
                condition="good",
                wearPercent=20,
            ),
            MaintenanceExplanation(
                component="timing-belt",
                text="Planeje.",
                condition="attention",
                wearPercent=80,
            ),
        ]
    )

    enforce_maintenance_quality(request, response)

    assert response.explanations[0].text == "Verifique."


def test_quality_rejects_missing_component():
    request = MaintenanceExplainRequest(**VALID_PAYLOAD)
    response = MaintenanceExplainResponse(
        explanations=[
            MaintenanceExplanation(
                component="timing-belt",
                text="Planeje.",
                condition="attention",
                wearPercent=80,
            )
        ]
    )

    with pytest.raises(ProviderError):
        enforce_maintenance_quality(request, response)


def test_quality_rejects_extra_component():
    request = MaintenanceExplainRequest(**VALID_PAYLOAD)
    response = MaintenanceExplainResponse(
        explanations=[
            MaintenanceExplanation(
                component="timing-belt", text="a", condition="good", wearPercent=10
            ),
            MaintenanceExplanation(
                component="engine-oil", text="b", condition="good", wearPercent=10
            ),
            MaintenanceExplanation(
                component="battery", text="c", condition="good", wearPercent=10
            ),
        ]
    )

    with pytest.raises(ProviderError):
        enforce_maintenance_quality(request, response)


async def test_stub_chain_returns_one_explanation_per_item():
    request = MaintenanceExplainRequest(**VALID_PAYLOAD)
    chain = ProviderChain([StubProvider()], log_metrics=False)

    response = await chain.explain(request)

    assert [entry.component for entry in response.explanations] == [
        "timing-belt",
        "engine-oil",
    ]


async def test_explain_endpoint_requires_api_key(async_client):
    response = await async_client.post("/maintenance/explain", json=VALID_PAYLOAD)

    assert response.status_code == 401


async def test_explain_endpoint_rejects_identifying_fields(async_client, auth_headers):
    response = await async_client.post(
        "/maintenance/explain",
        json={**VALID_PAYLOAD, "userId": "u-1"},
        headers=auth_headers,
    )

    assert response.status_code == 422


async def test_explain_endpoint_returns_explanations_with_stub(
    async_client, auth_headers
):
    response = await async_client.post(
        "/maintenance/explain",
        json=VALID_PAYLOAD,
        headers=auth_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert [entry["component"] for entry in body["explanations"]] == [
        "timing-belt",
        "engine-oil",
    ]


@pytest.mark.parametrize(
    "explanation",
    [
        {
            "component": "timing-belt",
            "text": "a",
            "condition": "urgent",
            "wearPercent": 10,
        },
        {
            "component": "timing-belt",
            "text": "a",
            "condition": "good",
            "wearPercent": 101,
        },
        {"component": "timing-belt", "text": "a", "condition": "good"},
    ],
)
def test_explanation_rejects_invalid_condition_or_wear(explanation):
    with pytest.raises(ValidationError):
        MaintenanceExplanation(**explanation)


def test_explanation_accepts_null_wear_when_data_is_not_enough():
    entry = MaintenanceExplanation(
        component="timing-belt", text="a", condition="attention", wearPercent=None
    )

    assert entry.wearPercent is None


def test_tyre_item_accepts_owner_tyre_data():
    payload = {
        **VALID_PAYLOAD,
        "items": [
            {
                "component": "front-tire",
                "serviceDate": None,
                "serviceKm": None,
                "tireWidth": 175,
                "tireAspect": 65,
                "tireRim": 13,
                "tireType": "winter",
                "tireDot": "2341",
            }
        ],
    }
    request = MaintenanceExplainRequest.model_validate(payload)
    assert request.items[0].tireDot == "2341"


def test_tyre_item_rejects_unknown_tyre_type():
    payload = {
        **VALID_PAYLOAD,
        "items": [
            {
                "component": "front-tire",
                "serviceDate": None,
                "serviceKm": None,
                "tireType": "snow",
            }
        ],
    }
    with pytest.raises(ValidationError):
        MaintenanceExplainRequest.model_validate(payload)
