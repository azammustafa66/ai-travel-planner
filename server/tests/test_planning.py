import unittest
from datetime import date
from decimal import Decimal

from pydantic import ValidationError

from app.agents.supervisor import rank
from app.models.activity import Activity
from app.models.budget import calculate_budget
from app.models.itinerary import Draft, check_schedule
from app.models.source import Rate, ResearchSource
from app.models.travel import TravelRequest

SOURCE = 'https://example.org/tours'
TRIP = {
    'origin': 'Bangalore',
    'travelers': 2,
    'budget': 30000,
    'currency': 'INR',
    'duration_days': 2,
}
ACT = {
    'name': 'Museum',
    'category': 'culture',
    'location': 'Goa',
    'description': 'Tour',
    'duration_minutes': 60,
    'min_price': 0,
    'max_price': 250,
    'currency': 'INR',
    'sources': [SOURCE],
    'researched_at': '2025-01-01T00:00:00Z',
    'opening_hours': [{'weekdays': [0, 1], 'opens': '09:00', 'closes': '16:00'}],
}
DRAFT = {
    'hotel': 0,
    'transport': 0,
    'daily_food': 500,
    'daily_extras': 200,
    'days': [
        {'day': 1, 'summary': 'Arrive', 'visits': [{'activity': 0, 'start': '10:00'}]},
        {'day': 2, 'summary': 'Return', 'visits': []},
    ],
}


class TestPlanning(unittest.TestCase):
    def test_empty_budget_has_decimal_totals_and_is_not_approved(self):
        trip = TravelRequest.model_validate(TRIP)
        budget = calculate_budget(trip, [], lambda *_: self.fail('Unexpected FX call'))
        self.assertIsInstance(budget.total_min, Decimal)
        self.assertIsInstance(budget.total_max, Decimal)
        self.assertEqual(budget.total_max, Decimal(0))
        self.assertFalse(budget.within_budget)

    def test_activity_unknowns_are_preserved(self):
        a = Activity(
            **ACT,
            weather_dependent=True,
            minimum_age=12,
            difficulty='moderate',
            accessibility='Stairs',
        )
        self.assertIsNone(a.booking_required)
        self.assertTrue(a.weather_dependent)
        self.assertEqual(a.min_price, 0)
        for bad in [
            {'min_price': 300},
            {'minimum_age': -1},
            {'sources': []},
            {'duration_minutes': 0},
            {'rating': 9},
            {'opening_hours': [{'weekdays': [8], 'opens': '09:00', 'closes': '08:00'}]},
        ]:
            with self.assertRaises(ValidationError):
                Activity(**(ACT | bad))

    def test_schedule_checks_windows_overlap_and_complete_days(self):
        a = Activity(**ACT)
        plan = Draft(**DRAFT)
        self.assertEqual(check_schedule(plan, [a], 2, date(2030, 1, 7)), [])
        self.assertTrue(check_schedule(plan, [a], 2, date(2030, 1, 9)))
        self.assertTrue(check_schedule(plan, [a], 3, None))
        plan.days[0].visits[0].start = __import__('datetime').time(15, 30)
        self.assertTrue(check_schedule(plan, [a], 2, None))
        plan.days[0].visits *= 2
        self.assertTrue(
            any('overlap' in s.lower() for s in check_schedule(plan, [a], 2, None))
        )

    def test_source_needs_web_url(self):
        with self.assertRaises(ValidationError):
            ResearchSource.model_validate(
                {'title': 'test', 'url': 'file:///tmp/a', 'text': 'abc'}
            )

    def test_fx_and_budget_check_high_estimate(self):
        trip = TravelRequest(**TRIP)

        def rate(base, quote):
            return Rate(
                base=base, quote=quote, rate=Decimal('82.5'), date=date(2026, 1, 1)
            )

        b = calculate_budget(
            trip,
            [
                ('hotel', 'USD', Decimal(100), Decimal(200)),
                ('train', 'INR', Decimal(10500), Decimal(14000)),
            ],
            rate,
        )
        self.assertEqual(b.total_min, 18750)
        self.assertEqual(b.total_max, 30500)
        self.assertFalse(b.within_budget)
        self.assertEqual(b.rates[0].rate, Decimal('82.5'))
        self.assertTrue(
            calculate_budget(
                TravelRequest(**TRIP, budget_flexibility_percent=5),
                [('all', 'INR', Decimal(30500), Decimal(30500))],
                rate,
            ).within_budget
        )

    def test_strict_cap_and_balanced_score(self):
        trip = TravelRequest(**TRIP)
        candidate = {
            'country': 'India',
            'description': 'Beach',
            'best_time_to_visit': 'Winter',
            'currency': 'INR',
            'highlights': ['Beach'],
            'recommendation_reason': 'Warm',
            'sources': [SOURCE],
            'interest_score': 80,
            'season_score': 60,
            'style_score': 90,
            'ideal_days': 2,
        }
        options = rank(
            trip,
            [
                candidate | {'name': 'A', 'estimated_cost': 25000},
                candidate | {'name': 'B', 'estimated_cost': 30001},
            ],
            None,
        )
        self.assertEqual(len(options), 1)
        self.assertAlmostEqual(options[0]['match_score'], 87)
