"""Represent draft selections, local visit times and the priced trip report."""

from datetime import date, time, timedelta
from decimal import Decimal

from pydantic import BaseModel, Field, field_validator

from app.models.accommodation import Accommodation
from app.models.activity import Activity
from app.models.budget import BudgetBreakdown
from app.models.transportation import Journey


class Visit(BaseModel):
    # Activity indices start at zero. Calendar days in the same draft start at one.
    activity: int = Field(ge=0, strict=True)
    start: time

    @field_validator('start')
    @classmethod
    def local_time(cls, value):
        if value.tzinfo is not None:
            raise ValueError('Use local time without an offset')
        return value


class Day(BaseModel):
    day: int = Field(gt=0, strict=True)
    summary: str = Field(min_length=1)
    visits: list[Visit]


class Draft(BaseModel):
    hotel: int | None = Field(default=None, ge=0, strict=True)
    transport: int = Field(ge=0, strict=True)
    daily_food: Decimal = Field(gt=0)
    daily_extras: Decimal = Field(ge=0)
    days: list[Day] = Field(min_length=1)


class RoundTrip(BaseModel):
    outbound: Journey
    inbound: Journey


class Itinerary(BaseModel):
    destination: str
    accommodation: Accommodation | None
    transport: RoundTrip
    activities: list[Activity]
    days: list[Day]
    budget: BudgetBreakdown
    warnings: list[str]
    sources: list[str]


def _minutes(value: time):
    return value.hour * 60 + value.minute + value.second / 60


def check_schedule(
    plan: Draft, activities: list[Activity], duration: int, start: date | None
) -> list[str]:
    """Return issues the planner can correct before pricing a draft."""
    issues = []
    if len(plan.days) != duration or any(
        d.day != i for i, d in enumerate(plan.days, 1)
    ):
        return ['Include each trip day once in chronological order']
    for day in plan.days:
        weekday = (start + timedelta(days=day.day - 1)).weekday() if start else None
        last_end = 0
        for visit in day.visits:
            if visit.activity >= len(activities):
                issues.append('Invalid activity index')
                continue
            activity = activities[visit.activity]
            begin = _minutes(visit.start)
            end = begin + activity.duration_minutes
            if begin < last_end:
                issues.append(
                    f'Day {day.day} has overlapping or out-of-order activities'
                )
            last_end = end
            # Without a start date, only check that some opening window fits.
            # A dated visit must fit a window on the actual weekday.
            if end > 1440 or (
                activity.opening_hours
                and not any(
                    (weekday is None or weekday in w.weekdays)
                    and _minutes(w.opens) <= begin
                    and end <= _minutes(w.closes)
                    for w in activity.opening_hours
                )
            ):
                issues.append(f'Day {day.day}: {activity.name} outside opening hours')
    return issues
