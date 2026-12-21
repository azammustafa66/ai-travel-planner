"""Use Gemini for selections and sequencing. Compute actual totals in Python."""

from datetime import datetime, timedelta

from app.agents.research import SECTIONS
from app.models.accommodation import Accommodation
from app.models.activity import Activity
from app.models.budget import calculate_budget
from app.models.itinerary import Draft, Itinerary, RoundTrip, check_schedule
from app.models.travel import TravelRequest


def _blocked(issues, sections):
    return {'report': None, 'issues': issues, 'sections': sections}


def _route_issues(route, trip, draft, activities):
    """Compare the two journeys with the requested cities, dates and local visits."""
    issues = []
    for journey, start, end, day in [
        (route.outbound, trip.origin, trip.destination, trip.start_date),
        (route.inbound, trip.destination, trip.origin, trip.end_date),
    ]:
        if (journey.origin.casefold(), journey.destination.casefold()) != (
            start.casefold(),
            end.casefold(),
        ):
            issues.append(f'Expected journey from {start} to {end}')
        departure = journey.legs[0].departure_time
        if day and departure and departure.date() != day:
            issues.append(f'Wrong departure date from {start}')
    arrival = route.outbound.legs[-1].arrival_time
    departure = route.inbound.legs[0].departure_time
    if departure and arrival and departure <= arrival:
        issues.append('Return must follow arrival')
    if trip.start_date:
        for day in draft.days:
            local_date = trip.start_date + timedelta(days=day.day - 1)
            for visit in day.visits:
                start = datetime.combine(local_date, visit.start)
                end = start + timedelta(
                    minutes=activities[visit.activity].duration_minutes
                )
                # Visits and the destination-side endpoints use local wall time.
                if arrival and start < arrival.replace(tzinfo=None):
                    issues.append(f'Day {day.day} visit starts before arrival')
                if departure and end > departure.replace(tzinfo=None):
                    issues.append(f'Day {day.day} visit ends after return departure')
    return issues


def plan(state, provider):
    """Resolve the draft's indices against research and price the selected itinerary.

    Missing or invalid choices block report creation. A valid plan over the
    spending cap remains visible so the traveler can see what needs to change.
    """
    trip = TravelRequest.model_validate(state['trip'])
    if trip.duration_days is None or trip.destination is None:
        return _blocked(['Choose a destination and trip duration before planning'], [])
    nights = trip.duration_days - 1
    choices = {s: state[s]['items'] for s in SECTIONS}
    missing = [s for s in SECTIONS if not choices[s] and (s != 'hotels' or nights)]
    if missing:
        return _blocked([f'No supported options for {s}' for s in missing], missing)

    draft = provider.ask(
        'Plan a feasible trip using ONLY listed options. Select hotel, transport and activities by ZERO-BASED index. '
        'Use null hotel for day trips. Include every day starting at 1 and at least one visit. '
        'Schedule visits in chronological local time using HH:MM. Consider arrival, travel, breaks, accessibility, opening hours and weather. '
        'Summaries describe the selected activities, without inventing facts, costs or bookings. '
        'Give daily_food and daily_extras estimates for the group in request currency excluding selected items. '
        'Favor plans that fit the high-end budget. Address feedback and review issues.',
        {
            'trip': state['trip'],
            'options': choices,
            'feedback': state.get('feedback', ''),
            'previous': state.get('report'),
            'issues': state.get('issues', []),
        },
        Draft,
    )
    activities = [Activity.model_validate(a) for a in choices['activities']]
    issues = check_schedule(draft, activities, trip.duration_days, trip.start_date)
    if draft.transport >= len(choices['transport']):
        issues.append('Choose a valid transport index')
    if nights and (draft.hotel is None or draft.hotel >= len(choices['hotels'])):
        issues.append('Choose a valid hotel index')
    if not any(d.visits for d in draft.days):
        issues.append('Schedule at least one researched visit')
    if issues:
        return _blocked(issues, [])
    hotel = (
        Accommodation.model_validate(choices['hotels'][draft.hotel]) if nights else None
    )
    route = RoundTrip.model_validate(choices['transport'][draft.transport])
    issues = _route_issues(route, trip, draft, activities)
    if issues:
        return _blocked(issues, ['transport'])

    items = []
    urls = set()
    warnings = [problem for s in SECTIONS for problem in state[s]['limitations']]
    warnings.append(
        'Prices are estimates. Recheck fares, taxes and availability before booking.'
    )
    if not trip.start_date:
        warnings.append(
            'Dates are flexible. Confirm weekday opening hours and schedules.'
        )
    if hotel:
        items.append(
            (
                'accommodation',
                hotel.currency,
                hotel.min_price_per_night * nights,
                hotel.max_price_per_night * nights,
            )
        )
        urls.update(map(str, hotel.sources))
        if hotel.taxes_included is not True:
            warnings.append('Hotel taxes may be additional.')
    for key, journey in (('outbound', route.outbound), ('return', route.inbound)):
        for currency, (low, high) in journey.cost_by_currency.items():
            items.append((key, currency, low, high))
        for leg in journey.legs:
            urls.update(map(str, leg.sources))
        if any(leg.departure_time is None for leg in journey.legs):
            warnings.append(f'Confirm {key} departure and connection times.')
    # Charge for each scheduled visit, including repeat visits. The activity
    # list also contains alternatives that the traveler will never pay for.
    for day in draft.days:
        for visit in day.visits:
            a = activities[visit.activity]
            items.append((a.name, a.currency, a.min_price, a.max_price))
            urls.update(map(str, a.sources))
            if a.weather_dependent:
                warnings.append(f'Check weather before {a.name}.')
            if a.booking_required:
                warnings.append(f'Reserve {a.name} in advance.')
            if a.minimum_age:
                warnings.append(f'{a.name} minimum age is {a.minimum_age}.')
            if not a.opening_hours:
                warnings.append(f'Verify the opening hours of {a.name}.')
    for label, daily in (
        ('food estimate', draft.daily_food),
        ('other daily expenses', draft.daily_extras),
    ):
        total = daily * trip.duration_days
        items.append((label, trip.currency, total, total))
    budget = calculate_budget(trip, items, provider.rate)
    if not budget.within_budget:
        issues.append(
            'High-end total exceeds the allowed group budget. Find less expensive alternatives.'
        )
    elif budget.total_max > trip.budget:
        warnings.append('This trip uses approved budget flexibility.')
    report = Itinerary(
        destination=trip.destination,
        accommodation=hotel,
        transport=route,
        activities=activities,
        days=draft.days,
        budget=budget,
        warnings=list(dict.fromkeys(warnings)),
        sources=sorted(urls),
    )
    return {
        'report': report.model_dump(mode='json'),
        'issues': issues,
        'sections': list(SECTIONS) if issues else [],
    }
