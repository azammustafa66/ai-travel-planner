"""Shortlist destinations within the user's cap before applying weighted scores."""

from decimal import Decimal

from pydantic import BaseModel, Field
from pydantic_extra_types.currency_code import Currency

from app.models.budget import calculate_budget
from app.models.destination import Destination


class Candidate(BaseModel):
    name: str
    country: str
    description: str
    best_time_to_visit: str
    estimated_cost: Decimal = Field(gt=0)
    currency: Currency
    highlights: list[str]
    recommendation_reason: str
    sources: list[str]
    interest_score: float = Field(ge=0, le=100)
    season_score: float = Field(ge=0, le=100)
    style_score: float = Field(ge=0, le=100)
    ideal_days: int = Field(gt=0)


def rank(trip, candidates, rate):
    """Return up to three distinct destinations ranked within the group spending cap."""
    options = {}
    for raw in candidates:
        c = Candidate.model_validate(raw)
        cost = calculate_budget(
            trip, [('trip', c.currency, c.estimated_cost, c.estimated_cost)], rate
        )
        if not cost.within_budget:
            continue
        # Flexibility affects eligibility. Only estimates at or below the
        # original budget receive the full 30 points for affordability.
        budget = min(1, trip.budget / cost.total_max)
        duration = min(trip.duration_days, c.ideal_days) / max(
            trip.duration_days, c.ideal_days
        )
        # The two ratios are in [0, 1]. Gemini supplies scores in [0, 100].
        score = (
            30 * float(budget)
            + 0.3 * c.interest_score
            + 15 * duration
            + 0.15 * c.season_score
            + 0.1 * c.style_score
        )
        fields = c.model_dump(include=set(Destination.model_fields))
        dest = Destination(**fields, match_score=round(score, 2))
        result = dest.model_dump(mode='json')
        result['budget_comparison'] = cost.model_dump(mode='json')
        options.setdefault((dest.name.casefold(), dest.country.casefold()), result)
    return sorted(options.values(), key=lambda item: item['match_score'], reverse=True)[
        :3
    ]
