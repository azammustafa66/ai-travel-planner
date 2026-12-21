"""Keep the original bounds and the rates used for every estimate."""

from collections.abc import Callable, Iterable
from decimal import Decimal

from pydantic import BaseModel

from app.models.source import Rate
from app.models.travel import TravelRequest


class Expense(BaseModel):
    category: str
    currency: str
    original_min: Decimal
    original_max: Decimal
    converted_min: Decimal
    converted_max: Decimal


class BudgetBreakdown(BaseModel):
    currency: str
    expenses: list[Expense]
    rates: list[Rate]
    total_min: Decimal
    total_max: Decimal
    limit: Decimal
    within_budget: bool


def calculate_budget(
    trip: TravelRequest,
    items: Iterable[tuple[str, str, Decimal, Decimal]],
    rate: Callable[[str, str], Rate],
) -> BudgetBreakdown:
    """Convert group expenses into the requested currency and check the upper total.

    Each item supplies a category, currency, low amount and high amount.
    The rate lookup takes the source currency first and the trip currency second.
    """
    rates = {}
    expenses: list[Expense] = []
    for category, currency, low, high in items:
        if not 0 <= low <= high:
            raise ValueError('Invalid expense range')
        multiplier = Decimal(1)
        # Reuse one dated rate per currency throughout this report, even if
        # the provider cache expires while processing the expense list.
        if currency != trip.currency:
            if currency not in rates:
                exchange = rate(currency, trip.currency)
                if (exchange.base, exchange.quote) != (currency, trip.currency):
                    raise ValueError('Unexpected currency pair')
                rates[currency] = exchange
            multiplier = rates[currency].rate
        expenses.append(
            Expense(
                category=category,
                currency=currency,
                original_min=low,
                original_max=high,
                converted_min=low * multiplier,
                converted_max=high * multiplier,
            )
        )
    # Starting with Decimal keeps an empty budget compatible with is_within_budget.
    lower = sum((e.converted_min for e in expenses), Decimal(0))
    upper = sum((e.converted_max for e in expenses), Decimal(0))
    return BudgetBreakdown(
        currency=trip.currency,
        expenses=expenses,
        rates=list(rates.values()),
        total_min=lower,
        total_max=upper,
        limit=trip.max_budget,
        within_budget=trip.is_within_budget(upper, trip.currency),
    )
