"""A scored destination recommendation for a specific trip."""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl
from pydantic_extra_types.currency_code import Currency


class Destination(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True, str_min_length=1, extra='forbid'
    )

    name: str
    country: str
    description: str
    best_time_to_visit: str
    estimated_cost: Decimal = Field(
        gt=0, allow_inf_nan=False, description='Estimated total trip cost for the group'
    )
    currency: Currency
    highlights: list[str] = Field(min_length=1)
    match_score: float = Field(
        ge=0,
        le=100,
        strict=True,
        allow_inf_nan=False,
        description='Combined score for trip constraints and traveler preferences',
    )
    recommendation_reason: str
    sources: list[HttpUrl] = Field(min_length=1)
