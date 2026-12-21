"""Local opening times and activity estimates for the group."""

from datetime import time
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    PastDatetime,
    model_validator,
)
from pydantic_extra_types.currency_code import Currency


class Hours(BaseModel):
    weekdays: list[Annotated[int, Field(strict=True, ge=0, le=6)]] = Field(min_length=1)
    opens: time
    closes: time

    @model_validator(mode='after')
    def check_hours(self) -> Self:
        if self.opens.tzinfo or self.closes.tzinfo or self.opens >= self.closes:
            raise ValueError(
                'Use local opening times in increasing order within one day'
            )
        return self


class Activity(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True, str_min_length=1, extra='forbid'
    )
    name: str
    category: str
    location: str
    description: str
    duration_minutes: int = Field(strict=True, gt=0, le=1440)
    min_price: Decimal = Field(ge=0, allow_inf_nan=False)
    max_price: Decimal = Field(ge=0, allow_inf_nan=False)
    currency: Currency
    rating: float | None = Field(default=None, ge=0, le=5, strict=True)
    booking_required: bool | None = None
    opening_hours: list[Hours] = Field(default_factory=list)
    preferred_time: str | None = None
    weather_dependent: bool | None = None
    difficulty: Literal['easy', 'moderate', 'strenuous'] | None = None
    minimum_age: int | None = Field(default=None, ge=0, strict=True)
    accessibility: str | None = None
    researched_at: Annotated[AwareDatetime, PastDatetime]
    sources: list[HttpUrl] = Field(min_length=1)

    @model_validator(mode='after')
    def check_range(self) -> Self:
        if self.min_price > self.max_price:
            raise ValueError('Activity price range is reversed')
        return self
