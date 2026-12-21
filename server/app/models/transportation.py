"""Individual travel segments and connected, multimodal journeys."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from itertools import pairwise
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

Fare = Annotated[Decimal, Field(ge=0, allow_inf_nan=False)]


def _minutes_between(start: datetime, end: datetime) -> float:
    """Compare instants even when the local UTC offset changes mid-trip."""
    return (end.astimezone(UTC) - start.astimezone(UTC)) / timedelta(minutes=1)


class TransportLeg(BaseModel):
    """One segment with a fare range covering the entire group."""

    model_config = ConfigDict(
        str_strip_whitespace=True, str_min_length=1, extra='forbid'
    )

    transport_mode: str
    operator: str | None = None
    origin: str
    destination: str
    departure_time: AwareDatetime | None = None
    arrival_time: AwareDatetime | None = None
    duration_minutes: float | None = Field(
        default=None, gt=0, strict=True, allow_inf_nan=False
    )
    travel_class: str | None = None
    stops: int | None = Field(default=None, ge=0, strict=True)

    min_price: Fare
    max_price: Fare
    currency: Currency
    price_status: Literal['estimated', 'verified_quote'] = 'estimated'
    researched_at: Annotated[AwareDatetime, PastDatetime]
    booking_url: HttpUrl | None = None
    sources: list[HttpUrl] = Field(min_length=1)

    @model_validator(mode='after')
    def check_fare_and_schedule(self) -> Self:
        if self.min_price > self.max_price:
            raise ValueError('min_price cannot exceed max_price')
        if self.departure_time is None and self.arrival_time is None:
            if self.duration_minutes is None:
                raise ValueError('Provide a schedule or duration_minutes')
            return self
        if self.departure_time is None or self.arrival_time is None:
            raise ValueError('Provide both departure_time and arrival_time')

        elapsed = _minutes_between(self.departure_time, self.arrival_time)
        if elapsed <= 0:
            raise ValueError('Arrival must be after departure')
        if self.duration_minutes is not None and self.duration_minutes != elapsed:
            raise ValueError('duration_minutes conflicts with the schedule')
        self.duration_minutes = elapsed
        return self


class Journey(BaseModel):
    """Ordered legs from the first pickup to the final destination."""

    model_config = ConfigDict(extra='forbid')

    legs: tuple[TransportLeg, ...] = Field(min_length=1)

    @model_validator(mode='after')
    def check_connections(self) -> Self:
        for previous, current in pairwise(self.legs):
            if previous.destination.casefold() != current.origin.casefold():
                raise ValueError(f'Next leg must depart from {previous.destination}')

        # Unscheduled legs between two fixed services must fit in the gap.
        last_arrival = None
        unscheduled_minutes = 0.0
        for leg in self.legs:
            if leg.departure_time is None:
                assert leg.duration_minutes is not None
                unscheduled_minutes += leg.duration_minutes
                continue
            if last_arrival is not None:
                gap = _minutes_between(last_arrival, leg.departure_time)
                if gap < unscheduled_minutes:
                    raise ValueError(f'Overlapping travel times at {leg.origin}')
            last_arrival = leg.arrival_time
            unscheduled_minutes = 0.0
        return self

    @property
    def origin(self) -> str:
        return self.legs[0].origin

    @property
    def destination(self) -> str:
        return self.legs[-1].destination

    @property
    def duration_minutes(self) -> float | None:
        """Door-to-door time, including waits when both endpoints are known."""
        if len(self.legs) == 1:
            return self.legs[0].duration_minutes
        start = self.legs[0].departure_time
        end = self.legs[-1].arrival_time
        if start is None or end is None:
            return None
        return _minutes_between(start, end)

    @property
    def transfer_minutes(self) -> float | None:
        total = self.duration_minutes
        if total is None:
            return None
        travel = sum(
            leg.duration_minutes
            for leg in self.legs
            if leg.duration_minutes is not None
        )
        return max(0.0, total - travel)

    @property
    def cost_by_currency(self) -> dict[str, tuple[Decimal, Decimal]]:
        """Sum minimum and maximum group fares without mixing currencies."""
        totals: dict[str, tuple[Decimal, Decimal]] = {}
        for leg in self.legs:
            low, high = totals.get(leg.currency, (Decimal(0), Decimal(0)))
            totals[leg.currency] = (low + leg.min_price, high + leg.max_price)
        return totals
