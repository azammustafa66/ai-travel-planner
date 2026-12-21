"""Validate destination recommendations without contacting external services."""

import unittest
from decimal import Decimal

from pydantic import ValidationError

from app.models.destination import Destination


class TestDestination(unittest.TestCase):
    def setUp(self):
        self.data = {
            'name': ' Goa ',
            'country': 'India',
            'description': 'A coastal destination.',
            'best_time_to_visit': 'November to February',
            'estimated_cost': '25000.50',
            'currency': 'inr',
            'highlights': [' Beaches ', 'Nightlife'],
            'match_score': 85,
            'recommendation_reason': 'Fits the group budget and beach preference.',
            'sources': ['https://example.org/goa'],
        }

    def assert_invalid(self, field, *values):
        for value in values:
            with self.subTest(field=field, value=value):
                with self.assertRaises(ValidationError) as error:
                    Destination.model_validate(self.data | {field: value})
                self.assertEqual(error.exception.errors()[0]['loc'][0], field)

    def test_recommendation_round_trips_as_json(self):
        result = Destination.model_validate(self.data)
        self.assertEqual(result.name, 'Goa')
        self.assertEqual(result.highlights, ['Beaches', 'Nightlife'])
        self.assertEqual(result.estimated_cost, Decimal('25000.50'))
        self.assertEqual(result.currency, 'INR')
        self.assertEqual(str(result.sources[0]), self.data['sources'][0])
        self.assertEqual(
            Destination.model_validate_json(result.model_dump_json()), result
        )

    def test_incomplete_recommendations_are_rejected(self):
        for field in self.data:
            with self.subTest(field=field):
                payload = self.data.copy()
                del payload[field]
                with self.assertRaises(ValidationError) as error:
                    Destination.model_validate(payload)
                self.assertEqual(error.exception.errors()[0]['loc'], (field,))

    def test_text_and_highlights_cannot_be_blank(self):
        for field in (
            'name',
            'country',
            'description',
            'best_time_to_visit',
            'recommendation_reason',
        ):
            self.assert_invalid(field, '', '   ')
        self.assert_invalid('highlights', [], ['Beaches', ' '])

    def test_cost_requires_positive_amount_and_recognized_currency(self):
        self.assert_invalid('estimated_cost', -1, 0, 'NaN', 'Infinity', True)
        self.assert_invalid('currency', 'ZZZ', 'rupees', '  ')

    def test_score_accepts_boundaries_and_fractional_values(self):
        for score in (0, 82.5, 100):
            with self.subTest(score=score):
                result = Destination.model_validate(self.data | {'match_score': score})
                self.assertEqual(result.match_score, score)

    def test_rejects_invalid_scores(self):
        self.assert_invalid('match_score', -0.1, 100.1, True, '85', float('nan'))

    def test_requires_at_least_one_web_source(self):
        self.assert_invalid('sources', [], ['not a URL'], ['file:///tmp/report'])
