"""The same trip constraints apply to form data and extracted requests."""

import unittest
from datetime import date, timedelta
from decimal import Decimal

from pydantic import ValidationError

from app.models import travel


class TestTravelRequest(unittest.TestCase):
    def setUp(self):
        self.trip = {
            'origin': 'Bangalore',
            'budget': '30000.50',
            'currency': 'INR',
            'travelers': 2,
        }
        self.today = date.today()
        self.next_year = self.today.year + 1

    def request(self, **changes):
        return travel.TravelRequest.model_validate(self.trip | changes)

    def test_duration_only_allows_destination_discovery(self):
        trip = self.request(duration_days=5, interests=['beaches', 'food'])
        self.assertIsNone(trip.destination)
        self.assertIsNone(trip.start_date)
        self.assertEqual(trip.budget, Decimal('30000.50'))
        self.assertEqual(trip.interests, ['beaches', 'food'])

    def test_known_destination_and_preferences_round_trip_as_json(self):
        trip = self.request(
            destination=' Goa ',
            duration_days=5,
            travel_style='budget',
            accommodation_type='hostel',
            transport_preferences=['train'],
            special_requirements='Vegetarian meals',
        )
        self.assertEqual(trip.destination, 'Goa')
        restored = travel.TravelRequest.model_validate_json(trip.model_dump_json())
        self.assertEqual(restored, trip)

    def test_origin_budget_currency_and_travelers_are_mandatory(self):
        for field in self.trip:
            with self.subTest(field=field):
                payload = self.trip | {'duration_days': 3}
                del payload[field]
                with self.assertRaises(ValidationError) as caught:
                    travel.TravelRequest.model_validate(payload)
                self.assertEqual(caught.exception.errors()[0]['loc'], (field,))

    def test_rejects_invalid_values(self):
        invalid = {
            'origin': ['  '],
            'destination': [' '],
            'budget': [0, -10, 'NaN', 'Infinity', None],
            'travelers': [0, -1, 1.5, True],
            'duration_days': [0, -1, 1.5, True],
            'currency': ['ZZZ', 'IN', 'rupees', ' '],
            'interests': [['  ']],
            'travel_style': ['unknown'],
            'accommodation_type': ['unknown'],
        }
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    with self.assertRaises(ValidationError) as caught:
                        self.request(**({'duration_days': 5} | {field: value}))
                    self.assertEqual(caught.exception.errors()[0]['loc'][0], field)

    def test_currency_is_normalized_without_changing_the_budget(self):
        for code in ('INR', 'USD', 'EUR', 'JPY'):
            with self.subTest(currency=code):
                trip = self.request(currency=f' {code.lower()} ', duration_days=2)
                self.assertEqual(trip.currency, code)
                self.assertEqual(trip.budget, Decimal('30000.50'))

    def test_budget_is_strict_by_default(self):
        trip = self.request(duration_days=5)
        self.assertEqual(trip.budget_flexibility_percent, 0)
        self.assertEqual(trip.max_budget, trip.budget)
        self.assertTrue(trip.is_within_budget(Decimal(28000), 'INR'))
        self.assertFalse(trip.is_within_budget(Decimal('30000.51'), 'INR'))

    def test_flexibility_sets_an_inclusive_limit_for_the_whole_group(self):
        for percent, limit in [(0, 30000), (5, 31500), (10, 33000), (20, 36000)]:
            with self.subTest(percent=percent):
                trip = self.request(
                    duration_days=5, budget=30000, budget_flexibility_percent=percent
                )
                self.assertEqual(trip.budget, Decimal(30000))
                self.assertEqual(trip.max_budget, Decimal(limit))
                self.assertTrue(trip.is_within_budget(Decimal(limit), 'INR'))
                self.assertFalse(
                    trip.is_within_budget(Decimal(limit) + Decimal('0.01'), 'INR')
                )

    def test_flexibility_does_not_round_the_limit_up(self):
        trip = self.request(duration_days=3, budget_flexibility_percent=5)
        self.assertEqual(trip.max_budget, Decimal('31500.525'))
        self.assertFalse(trip.is_within_budget(Decimal('31500.53'), 'INR'))

    def test_flexibility_must_be_an_explicit_integer_choice(self):
        for value in (-5, 7, 15, 25, '10', False, 5.0, 5.5, None):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                self.request(duration_days=3, budget_flexibility_percent=value)

    def test_different_currencies_require_conversion_before_comparison(self):
        trip = self.request(duration_days=3)
        with self.assertRaisesRegex(ValueError, 'INR'):
            trip.is_within_budget(Decimal(500), 'USD')

    def test_invalid_estimates_do_not_count_as_affordable(self):
        trip = self.request(duration_days=3)
        for amount in ('0', '-1', 'NaN', 'Infinity'):
            with self.subTest(amount=amount):
                self.assertFalse(trip.is_within_budget(Decimal(amount), 'INR'))

    def test_exact_dates_count_both_arrival_and_departure(self):
        trip = self.request(
            start_date=f'{self.next_year}-02-10', end_date=f'{self.next_year}-02-14'
        )
        self.assertEqual(trip.duration_days, 5)

    def test_same_day_trip_can_start_today(self):
        trip = self.request(start_date=self.today, end_date=self.today, duration_days=1)
        self.assertEqual(trip.duration_days, 1)

    def test_preferred_month_accepts_human_and_numeric_forms(self):
        for month in (f'February {self.next_year}', f'{self.next_year}-02'):
            with self.subTest(month=month):
                trip = self.request(travel_month=month, duration_days=5)
                self.assertEqual(trip.travel_month, f'{self.next_year}-02')
                self.assertIsNone(trip.start_date)

    def test_rejects_missing_past_or_contradictory_dates(self):
        yesterday = self.today - timedelta(days=1)
        tomorrow = self.today + timedelta(days=1)
        cases = [
            {},
            {'travel_month': f'{self.next_year}-02'},
            {'start_date': self.today},
            {'end_date': tomorrow},
            {'start_date': yesterday, 'end_date': tomorrow},
            {'start_date': tomorrow, 'end_date': self.today},
            {'start_date': self.today, 'end_date': tomorrow, 'duration_days': 1},
            {
                'start_date': self.today,
                'end_date': tomorrow,
                'travel_month': f'{self.next_year}-02',
            },
        ]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ValidationError):
                self.request(**case)

    def test_rejects_invalid_or_past_months(self):
        for month in (
            'February',
            '2030-13',
            'next summer',
            f'{self.today.year - 1}-01',
        ):
            with self.subTest(month=month), self.assertRaises(ValidationError):
                self.request(travel_month=month, duration_days=5)
