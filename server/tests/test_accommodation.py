"""Validate accommodation research using fictional prices and links."""

import unittest
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from pydantic import ValidationError

from app.models.accommodation import Accommodation


class TestAccommodation(unittest.TestCase):
    def setUp(self):
        self.data = {
            'name': ' Sea View Resort ',
            'accommodation_type': 'resort',
            'location': 'North Goa',
            'min_price_per_night': '3200.50',
            'max_price_per_night': '3800.75',
            'currency': 'inr',
            'researched_at': '2025-04-10T13:30:00+05:30',
            'sources': ['https://example.org/resort/rates'],
        }

    def stay(self, **changes):
        return Accommodation.model_validate(self.data | changes)

    def assert_invalid(self, field, *values):
        for value in values:
            with self.subTest(field=field, value=value):
                with self.assertRaises(ValidationError) as error:
                    self.stay(**{field: value})
                self.assertEqual(error.exception.errors()[0]['loc'][0], field)

    def test_estimate_preserves_decimal_range_and_unknown_details(self):
        stay = self.stay()
        self.assertEqual(stay.name, 'Sea View Resort')
        self.assertEqual(stay.currency, 'INR')
        self.assertEqual(stay.min_price_per_night, Decimal('3200.50'))
        self.assertEqual(stay.max_price_per_night, Decimal('3800.75'))
        self.assertEqual(stay.price_status, 'estimated')
        self.assertIsNone(stay.taxes_included)
        self.assertIsNone(stay.rating)
        self.assertIsNone(stay.review_count)
        self.assertEqual(stay.researched_at.utcoffset(), timedelta(hours=5, minutes=30))

    def test_verified_quote_round_trips_with_booking_details(self):
        stay = self.stay(
            price_status='verified_quote',
            min_price_per_night=3500,
            max_price_per_night=3500,
            rating=4.5,
            review_count=1250,
            amenities=[' Wi-Fi ', 'Pool'],
            taxes_included=False,
            booking_url='https://example.org/resort/book',
        )
        self.assertEqual(stay.price_status, 'verified_quote')
        self.assertEqual(stay.amenities, ['Wi-Fi', 'Pool'])
        self.assertIs(stay.taxes_included, False)
        self.assertEqual(
            Accommodation.model_validate_json(stay.model_dump_json()), stay
        )

    def test_single_price_and_booking_link_do_not_verify_a_quote(self):
        stay = self.stay(
            max_price_per_night='3200.50', booking_url='https://example.org/book'
        )
        self.assertEqual(stay.price_status, 'estimated')

    def test_research_fields_are_required(self):
        for field in self.data:
            with self.subTest(field=field):
                payload = self.data.copy()
                del payload[field]
                with self.assertRaises(ValidationError) as error:
                    Accommodation.model_validate(payload)
                self.assertEqual(error.exception.errors()[0]['loc'], (field,))

    def test_rejects_inverted_price_range(self):
        with self.assertRaisesRegex(ValidationError, 'min_price_per_night'):
            self.stay(max_price_per_night='3200.49')

    def test_rejects_invalid_prices_and_currency(self):
        for field in ('min_price_per_night', 'max_price_per_night'):
            self.assert_invalid(field, 0, -1, 'NaN', 'Infinity', True)
        self.assert_invalid('currency', 'ZZZ', 'rupees')

    def test_rejects_missing_timezone_future_time_and_invalid_status(self):
        tomorrow = datetime.now(UTC) + timedelta(days=1)
        self.assert_invalid('researched_at', '2025-04-10T13:30:00', tomorrow)
        self.assert_invalid('price_status', 'guaranteed', True)

    def test_requires_web_sources_and_valid_booking_links(self):
        self.assert_invalid('sources', [], ['file:///tmp/hotel'], ['invalid'])
        self.assert_invalid('booking_url', 'invalid', 'ftp://example.org/hotel')

    def test_rejects_invalid_property_and_review_details(self):
        self.assert_invalid('name', ' ')
        self.assert_invalid('location', ' ')
        self.assert_invalid('accommodation_type', 'unknown')
        self.assert_invalid('amenities', ['Pool', ' '])
        self.assert_invalid('rating', -1, 5.1, True)
        self.assert_invalid('review_count', -1, 3.5, True)
        self.assert_invalid('taxes_included', 'unknown', 1)
