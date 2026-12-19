import json

from app.api.dependencies import get_lookup_service
from app.main import app
from app.schemas.lookup import FuelType, LookupRequest
from app.services.lookup_service import LookupService
from app.services.providers.base import ProviderError
from app.services.providers.chain import ProviderChain
from app.services.providers.stub import StubProvider

VALID_PAYLOAD = {
    "brand": "Volkswagen",
    "model": "Polo",
    "name": "Polo",
    "year": 2015,
    "engine": "1.2 TSI",
    "fuelType": "gasoline",
    "doors": 5,
}

REQUEST = LookupRequest(
    brand="Renault",
    model="Clio",
    name="Clio",
    year=2018,
    engine="1.5 dCi",
    fuelType=FuelType.DIESEL,
)


class FailingProvider:
    def __init__(self, name: str):
        self.name = name

    async def generate(self, request, retrieved_chunks=None):
        raise ProviderError(f"{self.name} failed")


class WorkingProvider:
    name = "working"

    async def generate(self, request, retrieved_chunks=None):
        return await StubProvider().generate(request, retrieved_chunks)


async def _events(response) -> list[dict]:
    lines = [line async for line in response.aiter_lines() if line.startswith("data: ")]
    return [json.loads(line[len("data: ") :]) for line in lines]


async def test_chain_reports_each_attempt_and_the_validation_of_the_result():
    events: list[dict] = []
    chain = ProviderChain([FailingProvider("gemini"), WorkingProvider()])

    await chain.generate(REQUEST, [], on_progress=events.append)

    assert events[:3] == [
        {"phase": "provider", "attempt": 1, "attempts": 2, "provider": "gemini"},
        {"phase": "provider", "attempt": 2, "attempts": 2, "provider": "working"},
        {"phase": "validate"},
    ]
    assert events[-1]["phase"] == "validated"


async def test_lookup_stream_emits_retrieval_provider_and_validation_before_the_result(
    async_client, auth_headers
):
    async with async_client.stream(
        "POST", "/lookup/stream", json=VALID_PAYLOAD, headers=auth_headers
    ) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        events = await _events(response)

    assert events[0] == {"type": "phase", "phase": "retrieval"}
    assert any(
        event.get("phase") == "provider" and event.get("attempt") == 1
        for event in events
    )
    assert any(event.get("phase") == "retrieved" for event in events)
    assert any(event.get("phase") == "validated" for event in events)
    assert {"type": "phase", "phase": "validate"} in events
    assert events[-1]["type"] == "result"
    assert events[-1]["data"]["vehicle"]["brand"] == "Volkswagen"


async def test_lookup_stream_sends_the_503_status_when_all_providers_fail(
    async_client, auth_headers
):
    failing = LookupService(
        ProviderChain([FailingProvider("gemini"), FailingProvider("groq")])
    )
    app.dependency_overrides[get_lookup_service] = lambda: failing
    try:
        async with async_client.stream(
            "POST", "/lookup/stream", json=VALID_PAYLOAD, headers=auth_headers
        ) as response:
            assert response.status_code == 200
            events = await _events(response)
    finally:
        app.dependency_overrides.pop(get_lookup_service, None)

    assert events[-1] == {"type": "error", "status": 503}


async def test_lookup_stream_requires_the_api_key(async_client):
    response = await async_client.post("/lookup/stream", json=VALID_PAYLOAD)

    assert response.status_code == 401
