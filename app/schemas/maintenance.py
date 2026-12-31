from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.lookup import Locale

MaintenanceComponentId = Literal[
    "battery",
    "engine-oil",
    "spark-plugs",
    "air-conditioning",
    "timing-belt",
    "front-brakes",
    "rear-brakes",
    "front-suspension",
    "rear-suspension",
    "front-tire",
    "rear-tire",
    "front-headlight",
    "rear-headlight",
]

MAX_ODOMETER_KM = 2_000_000
MAX_ITEMS = 13
MAX_EXPLANATION_LENGTH = 400


class MaintenanceVehicle(BaseModel):
    """Catalog-level vehicle description. No ids, plates or owner data."""

    model_config = ConfigDict(extra="forbid")

    brand: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=80)
    year: int = Field(ge=1900, le=2100)
    engine: str = Field(min_length=1, max_length=40)


class MaintenanceItem(BaseModel):
    """A component the owner saved a service for.

    No computed state: the AI estimates.
    """

    model_config = ConfigDict(extra="forbid")

    component: MaintenanceComponentId
    serviceDate: date | None = None
    serviceKm: int | None = Field(default=None, ge=0, le=MAX_ODOMETER_KM)
    # Tyre components only, from the owner's workshop form.
    tireWidth: int | None = Field(default=None, ge=0, le=1000)
    tireAspect: int | None = Field(default=None, ge=0, le=100)
    tireRim: int | None = Field(default=None, ge=0, le=100)
    tireType: Literal["summer", "winter", "all-season"] | None = None
    tireDot: str | None = Field(default=None, max_length=10)


class MaintenanceExplainRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    language: Locale
    vehicle: MaintenanceVehicle
    # Vehicle-level data, the same for every item.
    currentKm: int | None = Field(default=None, ge=0, le=MAX_ODOMETER_KM)
    # The date the owner reported currentKm.
    readingDate: date | None = None
    purchaseDate: date | None = None
    items: list[MaintenanceItem] = Field(min_length=1, max_length=MAX_ITEMS)


MaintenanceCondition = Literal["good", "attention", "critical"]


class MaintenanceExplanation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    component: MaintenanceComponentId
    text: str = Field(min_length=1, max_length=MAX_EXPLANATION_LENGTH)
    # Estimated state of the component from the owner's data.
    condition: MaintenanceCondition
    # Share of the expected service life already used, capped at 100.
    # Null when the data is not enough for an estimate.
    wearPercent: int | None = Field(ge=0, le=100)


class MaintenanceExplainResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    explanations: list[MaintenanceExplanation]


class MaintenanceTranslateItem(BaseModel):
    """One explanation text to translate. Vehicle data is not sent for translation."""

    model_config = ConfigDict(extra="forbid")

    component: MaintenanceComponentId
    text: str = Field(min_length=1, max_length=MAX_EXPLANATION_LENGTH)


class MaintenanceTranslateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sourceLanguage: Locale
    targetLanguage: Locale
    items: list[MaintenanceTranslateItem] = Field(min_length=1, max_length=MAX_ITEMS)


class MaintenanceTranslateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    translations: list[MaintenanceTranslateItem]
