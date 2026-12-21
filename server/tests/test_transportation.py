"""Exercise routes with fictional schedules and group fares."""

import unittest
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from pydantic import ValidationError

from app.models.transportation import Journey, TransportLeg


class TestTransportation(unittest.TestCase):
    def setUp(self):
        self.flight = {
            'transport_mode': 'flight',
            'operator': 'Example Airways',
            'origin': 'BLR',
            'destination': 'GOI',
            'departure_time': '2030-02-10T08:30:00+05:30',
            'arrival_time': '2030-02-10T09:45:00+05:30',
            'min_price': '7000.50',
            'max_price': '8000.75',
            'currency': 'inr',
            'travel_class': 'economy',
            'stops': 0,
            'researched_at': '2025-04-10T12:00:00Z',
            'booking_url': 'https://example.org/book',
            'sources': ['https://example.org/fares'],
        }
        self.cab = {
            'transport_mode': 'cab',
            'origin': 'Home',
            'destination': ' blr ',
            'departure_time': '2030-02-10T06:00:00+05:30',
            'arrival_time': '2030-02-10T06:45:00+05:30',
            'min_price': 500,
            'max_price': 650,
            'currency': 'INR',
            'researched_at': '2025-04-10T12:00:00Z',
            'sources': ['https://example.org/cab'],
        }

    def test_direct_leg_preserves_quote_and_derives_duration(self):
        route = Journey.model_validate(
            {'legs': [self.flight | {'price_status': 'verified_quote'}]}
        )
        self.assertEqual(route.legs[0].price_status, 'verified_quote')
        self.assertEqual(route.legs[0].duration_minutes, 75)
        self.assertEqual(route.duration_minutes, 75)
        self.assertEqual(route.transfer_minutes, 0)

    def test_multimodal_trip_includes_both_waits_and_group_fares(self):
        last_cab = self.cab | {
            'origin': 'GOI',
            'destination': 'Hotel',
            'departure_time': '2030-02-10T10:15:00+05:30',
            'arrival_time': '2030-02-10T11:00:00+05:30',
        }
        route = Journey.model_validate({'legs': [self.cab, self.flight, last_cab]})
        self.assertEqual(route.origin, 'Home')
        self.assertEqual(route.destination, 'Hotel')
        self.assertEqual(route.legs[0].price_status, 'estimated')
        self.assertEqual(route.transfer_minutes, 135)
        self.assertEqual(route.duration_minutes, 300)
        self.assertEqual(
            route.cost_by_currency, {'INR': (Decimal('8000.50'), Decimal('9300.75'))}
        )
        self.assertEqual(Journey.model_validate_json(route.model_dump_json()), route)

    def test_different_currencies_remain_separate(self):
        route = Journey.model_validate(
            {'legs': [self.cab, self.flight | {'currency': 'USD'}]}
        )
        self.assertEqual(
            route.cost_by_currency,
            {
                'INR': (Decimal(500), Decimal(650)),
                'USD': (Decimal('7000.50'), Decimal('8000.75')),
            },
        )

    def test_overnight_trip_uses_actual_elapsed_time(self):
        leg = TransportLeg.model_validate(
            self.flight
            | {
                'departure_time': '2030-02-10T23:30:00+05:30',
                'arrival_time': '2030-02-11T01:00:00+04:00',
            }
        )
        self.assertEqual(leg.duration_minutes, 180)

    def test_duration_only_leg_does_not_invent_a_transfer_time(self):
        flexible = self.cab | {
            'departure_time': None,
            'arrival_time': None,
            'duration_minutes': 45,
        }
        self.assertEqual(
            Journey.model_validate({'legs': [flexible]}).duration_minutes, 45
        )
        route = Journey.model_validate({'legs': [flexible, self.flight]})
        self.assertIsNone(route.transfer_minutes)
        self.assertIsNone(route.duration_minutes)

    def test_rejects_incomplete_or_inconsistent_schedule(self):
        for changes in [
            {'arrival_time': None},
            {'departure_time': None, 'arrival_time': None},
            {'departure_time': '2030-02-10T08:30:00'},
            {'arrival_time': self.flight['departure_time']},
            {'arrival_time': '2030-02-10T09:45:00+08:00'},
            {'duration_minutes': 70},
            {'duration_minutes': 0},
        ]:
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                TransportLeg.model_validate(self.flight | changes)

    def test_rejects_empty_disconnected_or_overlapping_routes(self):
        for legs in [
            [],
            [self.cab, self.flight | {'origin': 'Other airport'}],
            [self.cab, self.flight | {'departure_time': '2030-02-10T01:00:00Z'}],
        ]:
            with self.subTest(legs=legs), self.assertRaises(ValidationError):
                Journey.model_validate({'legs': legs})

    def test_flexible_connection_must_fit_between_fixed_services(self):
        shuttle = self.cab | {
            'transport_mode': 'shuttle',
            'origin': 'BLR',
            'destination': 'Terminal 2',
            'departure_time': None,
            'arrival_time': None,
            'duration_minutes': 30,
            'min_price': 0,
            'max_price': 0,
        }
        flight = self.flight | {'origin': 'Terminal 2'}
        route = Journey.model_validate({'legs': [self.cab, shuttle, flight]})
        self.assertEqual(route.duration_minutes, 225)
        self.assertEqual(route.transfer_minutes, 75)
        with self.assertRaises(ValidationError):
            Journey.model_validate(
                {'legs': [self.cab, shuttle | {'duration_minutes': 110}, flight]}
            )

    def test_rejects_bad_fares_and_research_metadata(self):
        invalid = {
            'transport_mode': [' '],
            'origin': [' '],
            'destination': [' '],
            'min_price': [-1, 'NaN', 9000],
            'max_price': [-1, 'Infinity'],
            'currency': ['ZZZ'],
            'stops': [-1, 1.5, True],
            'price_status': ['guaranteed'],
            'researched_at': [
                '2025-01-01T10:00:00',
                datetime.now(UTC) + timedelta(days=1),
            ],
            'booking_url': ['not a url'],
            'sources': [[], ['file:///tmp/tickets']],
        }
        for field, values in invalid.items():
            for value in values:
                with (
                    self.subTest(field=field, value=value),
                    self.assertRaises(ValidationError),
                ):
                    TransportLeg.model_validate(self.flight | {field: value})
