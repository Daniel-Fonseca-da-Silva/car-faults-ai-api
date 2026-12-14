import unicodedata
from enum import Enum
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

# Vehicle input fields: letters (incl. common European accents), digits,
# spaces and automotive punctuation only - rejects control chars/newlines
# that could be used to smuggle instructions into the LLM prompt.
_VEHICLE_FIELD_MAX_LENGTH = 64
_VEHICLE_FIELD_PATTERN = r"^[A-Za-zÀ-ÖØ-öø-ÿ0-9 .\-/()+]+$"

# LLM output prose (titles, descriptions, summaries, steps): intentionally
# loose so provider text is not rejected for ordinary punctuation. We still
# NFC-normalize, map a few typographic characters, strip C0 controls (keep
# newlines), and reject angle brackets to block basic HTML/script markup.
_PROSE_PUNCTUATION_NORMALIZATION = {
    "‘": "'",
    "’": "'",
    "ʼ": "'",
    "–": "-",
    "—": "-",
    "“": '"',
    "”": '"',
    "«": '"',
    "»": '"',
    "…": "...",
    "\u00a0": " ",
}


def _normalize_llm_prose(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    value = unicodedata.normalize("NFC", value)
    for source, replacement in _PROSE_PUNCTUATION_NORMALIZATION.items():
        value = value.replace(source, replacement)
    value = "".join(
        ch for ch in value if ch == "\n" or (ord(ch) >= 32 and ord(ch) != 127)
    )
    if "<" in value or ">" in value:
        raise ValueError("HTML/angle brackets are not allowed in prose fields")
    return value


_NAME_MAX_LENGTH = 200
_TITLE_MAX_LENGTH = 200
_DESCRIPTION_MAX_LENGTH = 4000
_SUMMARY_MAX_LENGTH = 200
_STEPS_MAX_LENGTH = 8000
_SOURCE_MAX_LENGTH = 200

VehicleField = Annotated[
    str,
    Field(
        min_length=1,
        max_length=_VEHICLE_FIELD_MAX_LENGTH,
        pattern=_VEHICLE_FIELD_PATTERN,
    ),
]
Source = Annotated[str, Field(max_length=_SOURCE_MAX_LENGTH)]

TitleField = Annotated[
    str,
    BeforeValidator(_normalize_llm_prose),
    Field(max_length=_TITLE_MAX_LENGTH),
]
DescriptionField = Annotated[
    str,
    BeforeValidator(_normalize_llm_prose),
    Field(max_length=_DESCRIPTION_MAX_LENGTH),
]
SummaryField = Annotated[
    str,
    BeforeValidator(_normalize_llm_prose),
    Field(max_length=_SUMMARY_MAX_LENGTH),
]
StepsField = Annotated[
    str,
    BeforeValidator(_normalize_llm_prose),
    Field(max_length=_STEPS_MAX_LENGTH),
]


class IssueSeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class FuelType(str, Enum):
    GASOLINE = "gasoline"
    DIESEL = "diesel"
    ELECTRIC = "electric"
    GPL = "gpl"
    HYBRID = "hybrid"
    ETHANOL = "ethanol"
    FLEX = "flex"


class Locale(str, Enum):
    PT_PT = "pt-PT"
    PT_BR = "pt-BR"
    EN_GB = "en-GB"
    EN_US = "en-US"
    ES_ES = "es-ES"
    ES_MX = "es-MX"
    FR_FR = "fr-FR"
    DE_DE = "de-DE"
    IT_IT = "it-IT"


class LookupRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    brand: VehicleField
    model: VehicleField
    name: VehicleField | None = None
    year: Annotated[int, Field(ge=1900, le=2030)]
    engine: VehicleField
    fuelType: FuelType
    doors: Annotated[int | None, Field(ge=0, le=10)] = None
    language: Locale = Locale.EN_GB


class TechSpecs(BaseModel):
    """Structured, alignment-checked technical specs - no free-form dict."""

    model_config = ConfigDict(extra="forbid")

    power_hp: int | None = None

    @model_validator(mode="before")
    @classmethod
    def _rename_hp_alias(cls, data: Any) -> Any:
        """Rename a provider's stray "hp" key to the canonical "power_hp"."""
        if isinstance(data, dict) and "hp" in data:
            data = dict(data)
            hp_value = data.pop("hp")
            data.setdefault("power_hp", hp_value)
        return data


class AiFixResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: SummaryField
    steps: StepsField

    @model_validator(mode="before")
    @classmethod
    def _drop_legacy_cost(cls, data: Any) -> Any:
        """Drop a stray "estimatedCostEur" (removed field) instead of rejecting it."""
        if isinstance(data, dict) and "estimatedCostEur" in data:
            data = dict(data)
            data.pop("estimatedCostEur")
        return data


class AiKnownIssueResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: TitleField
    description: DescriptionField
    severity: IssueSeverity
    typicalKm: int | None = None
    sources: list[Source] | None = None
    fixes: list[AiFixResult]


class AiVehicleResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    brand: str
    model: str
    name: str | None = Field(
        default=None,
        max_length=_NAME_MAX_LENGTH,
        description=(
            'Commercial name including generation when known, e.g. "Polo 6N1". '
            "Null when no name was given."
        ),
    )
    year: int
    engine: str
    doors: int | None = None
    fuelType: FuelType | None = None
    techSpecs: TechSpecs | None = None


class LookupResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vehicle: AiVehicleResult
    knownIssues: list[AiKnownIssueResult]
