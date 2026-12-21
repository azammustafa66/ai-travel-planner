"""Record when a web page was fetched and which date an exchange rate represents."""

from datetime import UTC, datetime
from datetime import date as Date
from decimal import Decimal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl
from pydantic_extra_types.currency_code import Currency


class ResearchSource(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, str_min_length=1)
    url: HttpUrl
    title: str
    text: str
    retrieved_at: AwareDatetime = Field(default_factory=lambda: datetime.now(UTC))


class Rate(BaseModel):
    base: Currency
    quote: Currency
    date: Date
    rate: Decimal = Field(gt=0, allow_inf_nan=False)
