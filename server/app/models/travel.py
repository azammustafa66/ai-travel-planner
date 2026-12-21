"""Validated trip details shared by structured and natural-language inputs."""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_extra_types.currency_code import Currency

NonBlank = Annotated[str, Field(min_length=1)]
Count = Annotated[int, Field(strict=True, gt=0)]


class TravelStyle(StrEnum):
    BUDGET = 'budget'
    MID_RANGE = 'mid_range'
    LUXURY = 'luxury'


class AccommodationType(StrEnum):
    HOTEL = 'hotel'
    HOSTEL = 'hostel'
    RESORT = 'resort'
    HOMESTAY = 'homestay'
    APARTMENT = 'apartment'


class TravelRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra='forbid')

    origin: NonBlank
    destination: NonBlank | None = None
    travelers: Count
    budget: Decimal = Field(
        gt=0, allow_inf_nan=False, description='Total trip budget for the whole group'
    )
    currency: Currency
    budget_flexibility_percent: Literal[0, 5, 10, 20] = 0

    start_date: date | None = None
    end_date: date | None = None
    duration_days: Count | None = None
    travel_month: str | None = None

    interests: list[NonBlank] = Field(default_factory=list)
    travel_style: TravelStyle | None = None
    accommodation_type: AccommodationType | None = None
    transport_preferences: list[NonBlank] = Field(default_factory=list)
    special_requirements: NonBlank | None = None

    @field_validator('budget_flexibility_percent', mode='before')
    @classmethod
    def require_integer_percent(cls, value: object) -> int:
        # Python treats False as equal to 0 and 5.0 as equal to 5.
        if type(value) is not int:
            raise ValueError('Budget flexibility must be an integer percentage')
        return value

    @property
    def max_budget(self) -> Decimal:
        """Inclusive cap for the entire group, in the request currency."""
        return self.budget * (100 + self.budget_flexibility_percent) / 100

    def is_within_budget(self, estimated_cost: Decimal, currency: str) -> bool:
        """Check the trip estimate before ranking a destination."""
        if currency.upper() != self.currency:
            raise ValueError(
                f'Convert the estimate to {self.currency} before comparison'
            )
        return estimated_cost.is_finite() and 0 < estimated_cost <= self.max_budget

    @field_validator('travel_month')
    @classmethod
    def normalize_month(cls, value: str | None) -> str | None:
        if value is None:
            return None
        for pattern in ('%Y-%m', '%B %Y'):
            try:
                month = datetime.strptime(value, pattern).date()
            except ValueError:
                continue
            if month < date.today().replace(day=1):
                raise ValueError('Travel month cannot be in the past')
            return month.strftime('%Y-%m')
        raise ValueError('Use YYYY-MM or a full month name and year')

    @model_validator(mode='after')
    def validate_schedule(self) -> Self:
        """Derive an inclusive day count or preserve a flexible trip without dates."""
        if self.start_date is None and self.end_date is None:
            if self.duration_days is None:
                raise ValueError('Provide travel dates or duration_days')
            return self

        if self.start_date is None or self.end_date is None:
            raise ValueError('Provide start_date and end_date together')
        if self.start_date < date.today():
            raise ValueError('Start date cannot be in the past')
        if self.end_date < self.start_date:
            raise ValueError('End date cannot precede start date')
        if self.travel_month and self.travel_month != self.start_date.strftime('%Y-%m'):
            raise ValueError('Travel month must match the start date')

        days = (self.end_date - self.start_date).days + 1
        if self.duration_days is not None and self.duration_days != days:
            raise ValueError('Duration must count both the arrival and departure days')
        self.duration_days = days
        return self
