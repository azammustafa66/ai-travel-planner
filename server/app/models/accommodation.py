"""An accommodation option and the evidence for its nightly prices."""

from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    PastDatetime,
    StrictBool,
    model_validator,
)
from pydantic_extra_types.currency_code import Currency

from app.models.travel import AccommodationType

NightlyPrice = Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]


class Accommodation(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True, str_min_length=1, extra='forbid'
    )

    name: str
    accommodation_type: AccommodationType
    location: str

    min_price_per_night: NightlyPrice
    max_price_per_night: NightlyPrice
    currency: Currency
    taxes_included: StrictBool | None = None
    price_status: Literal['estimated', 'verified_quote'] = 'estimated'
    researched_at: Annotated[AwareDatetime, PastDatetime]
    sources: list[HttpUrl] = Field(min_length=1)

    rating: float | None = Field(default=None, ge=0, le=5, strict=True)
    review_count: int | None = Field(default=None, ge=0, strict=True)
    amenities: list[str] = Field(default_factory=list)
    booking_url: HttpUrl | None = None

    @model_validator(mode='after')
    def check_price_range(self) -> Self:
        if self.min_price_per_night > self.max_price_per_night:
            raise ValueError('min_price_per_night cannot exceed max_price_per_night')
        return self
