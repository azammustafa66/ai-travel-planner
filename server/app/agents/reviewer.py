"""The reviewer can raise concerns, never waive deterministic constraints."""

from typing import Literal

from pydantic import BaseModel, Field

Section = Literal['hotels', 'transport', 'activities']


class Review(BaseModel):
    issues: list[str]
    sections: list[Section] = Field(default_factory=list)


def review(state, provider):
    """Send unresolved issues back for correction or surface them to the traveler."""
    issues = state['issues']
    sections = state['sections']
    # The model only evaluates plans that passed the schedule and budget checks.
    if not issues:
        result = provider.ask(
            'Independently review this itinerary against the trip and feedback. Check connections, feasibility, '
            'source coverage, weather, age, accessibility, preferences, and price conflicts. '
            'Return actionable blocking issues only. Return an empty issues list if acceptable. '
            'Include sections requiring new research only, leave empty for scheduling changes.',
            {
                'trip': state['trip'],
                'report': state['report'],
                'feedback': state.get('feedback', ''),
                'evidence': {
                    key: state[key].get('excerpts', {})
                    for key in ('hotels', 'activities', 'transport')
                },
            },
            Review,
        )
        issues = result.issues
        sections = result.sections if issues else []
    count = state['corrections']
    retry = bool(issues) and count < provider.settings.review_rounds
    return {
        'issues': issues,
        'sections': sections,
        'corrections': count + int(retry),
        'status': 'correcting' if retry else ('needs_changes' if issues else 'review'),
    }
