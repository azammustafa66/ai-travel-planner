"""Real LangGraph, HTTP routes and SQLite with deterministic provider replies."""

import tempfile
import unittest
from collections import Counter
from pathlib import Path
from threading import Barrier

from fastapi.testclient import TestClient

from app.main import create_app
from app.models.source import ResearchSource
from app.services.providers import ProviderError
from tests.test_planning import ACT, DRAFT, SOURCE, TRIP
from tests.test_providers import settings

STAMP = '2025-01-01T00:00:00Z'
BASE = {'currency': 'INR', 'researched_at': STAMP, 'sources': [SOURCE]}
HOTEL = BASE | {
    'name': 'Bay',
    'location': 'Goa',
    'accommodation_type': 'hotel',
    'min_price_per_night': 2000,
    'max_price_per_night': 2500,
    'taxes_included': True,
}
LEG = BASE | {
    'transport_mode': 'train',
    'origin': 'Bangalore',
    'destination': 'Goa',
    'min_price': 1500,
    'max_price': 2000,
    'duration_minutes': 300,
}
ROUTE = {
    'outbound': {'legs': [LEG]},
    'inbound': {'legs': [LEG | {'origin': 'Goa', 'destination': 'Bangalore'}]},
}
DEST = {
    'name': 'Goa',
    'country': 'India',
    'description': 'Coast',
    'best_time_to_visit': 'Winter',
    'estimated_cost': 10000,
    'currency': 'INR',
    'highlights': ['Museum'],
    'recommendation_reason': 'Culture',
    'sources': [SOURCE],
    'interest_score': 85,
    'style_score': 90,
    'season_score': 80,
    'ideal_days': 2,
}
KNOWN = TRIP | {'destination': 'Goa'}


class Fake:
    def __init__(self):
        self.settings = settings(research_rounds=2, review_rounds=1)
        self.calls = Counter()
        self.results = {
            'Hotels': [HOTEL],
            'Transport': [ROUTE],
            'Activities': [ACT],
            'Destinations': [DEST],
        }
        self.barrier: Barrier | None = None
        self.reject = False
        self.fail = False
        self.followup = False

    def rate(self, *_):
        raise AssertionError('No exchange needed')

    def search(self, query):
        if self.fail:
            raise ProviderError('Firecrawl unavailable')
        if self.barrier:
            self.barrier.wait(timeout=5)
        return [
            ResearchSource.model_validate(
                {
                    'url': SOURCE,
                    'title': 'Fixture',
                    'text': 'Evidence',
                    'retrieved_at': STAMP,
                }
            )
        ]

    def ask(self, task, payload, schema):
        key = schema.__name__
        self.calls[key] += 1
        if key == 'Extraction':
            data = {
                'details': KNOWN if len(payload['messages']) > 1 else {},
                'missing': [],
            }
        elif key in self.results:
            more = self.followup and self.calls[key] == 1
            data = {
                'items': self.results[key],
                'sufficient': not more,
                'follow_up': 'more prices' if more else '',
                'limitations': [],
            }
        elif key == 'Draft':
            data = DRAFT
        elif key == 'Review':
            data = {
                'issues': ['check transit']
                if self.reject and self.calls[key] == 1
                else [],
                'sections': ['transport'],
            }
        else:
            raise AssertionError(key)
        return schema.model_validate(data)


class TestWorkflow(unittest.TestCase):
    def setUp(self):
        self.db = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'trip.db'
        self.p = Fake()

    def client(self):
        return TestClient(create_app(providers=self.p, db_path=self.db))

    def start(self, client, trip=KNOWN):
        response = client.post('/trips', json={'trip': trip})
        self.assertEqual(response.status_code, 201, response.text[:300])
        return response.json()

    def resume(self, c, record, action, **kwargs):
        response = c.post(
            '/trips/' + record['id'] + '/resume',
            json={'action': action, 'checkpoint': record['checkpoint'], **kwargs},
        )
        self.assertEqual(response.status_code, 200, response.text[:300])
        return response.json()

    def test_discover_pause_restart_select_review_and_approve(self):
        with self.client() as c:
            s = self.start(c, TRIP)
            self.assertEqual(s['status'], 'choose_destination')
            self.assertEqual(s['options'][0]['name'], 'Goa')
            self.assertFalse(self.p.calls['Draft'])
        with self.client() as c:
            url = '/trips/' + s['id']
            self.assertEqual(c.get(url).json()['checkpoint'], s['checkpoint'])
            self.assertEqual(
                c.post(
                    url + '/resume',
                    json={
                        'action': 'choose',
                        'choice': 44,
                        'checkpoint': s['checkpoint'],
                    },
                ).status_code,
                422,
            )
            draft = self.resume(c, s, 'choose', choice=0)
            self.assertEqual(draft['status'], 'review', draft)
            self.assertEqual(draft['report']['budget']['total_max'], '8150')
            self.assertIn(SOURCE, draft['report']['sources'])
            self.assertEqual(
                c.post(
                    url + '/resume',
                    json={
                        'action': 'choose',
                        'choice': 0,
                        'checkpoint': s['checkpoint'],
                    },
                ).status_code,
                409,
            )
            approved = self.resume(c, draft, 'approve')
            self.assertEqual(approved['status'], 'complete')
            self.assertEqual(c.get(url).json()['status'], 'complete')

    def test_known_destination_parallel_and_selective_revision(self):
        self.p.barrier = Barrier(3)
        with self.client() as c:
            r = self.start(c)
            self.assertEqual(r['status'], 'review')
            self.p.barrier = None
            r = self.resume(
                c, r, 'revise', message='Find more museums', sections=['activities']
            )
            self.assertEqual(r['status'], 'review')
            self.assertEqual(self.p.calls['Hotels'], 1)
            self.assertEqual(self.p.calls['Activities'], 2)

    def test_clarification(self):
        with self.client() as c:
            r = c.post('/trips', json={'message': 'A trip from Bangalore'}).json()
            self.assertEqual(r['status'], 'clarify')
            r = self.resume(
                c, r, 'clarify', message='Goa, 2 travelers, 2 days, INR 30000.50'
            )
            self.assertEqual(r['status'], 'review')

    def test_research_and_review_correction_bounds(self):
        self.p.reject = True
        self.p.followup = True
        with self.client() as c:
            self.assertEqual(self.start(c)['status'], 'review')
        self.assertEqual(self.p.calls['Hotels'], 2)
        self.assertEqual(self.p.calls['Transport'], 3)
        self.assertEqual(self.p.calls['Review'], 2)

    def test_no_fabricated_citations(self):
        self.p.results['Hotels'] = [HOTEL | {'sources': ['https://invented.example/']}]
        with self.client() as c:
            r = self.start(c)
            self.assertEqual(r['status'], 'needs_changes')
            self.assertLessEqual(self.p.calls['Hotels'], 4)
            self.assertNotIn('invented.example', str(r))
            self.assertEqual(
                c.post(
                    '/trips/' + r['id'] + '/resume',
                    json={'action': 'approve', 'checkpoint': r['checkpoint']},
                ).status_code,
                409,
            )

    def test_over_budget_is_blocked_and_can_change_request(self):
        with self.client() as c:
            r = self.start(c, KNOWN | {'budget': 100})
            self.assertEqual(r['status'], 'needs_changes')
            self.assertFalse(r['report']['budget']['within_budget'])
            self.assertEqual(
                self.resume(c, r, 'revise', trip=KNOWN)['status'], 'review'
            )

    def test_invalid_inputs_and_missing_trip(self):
        with self.client() as c:
            self.assertEqual(
                c.post(
                    '/trips', json={'trip': TRIP, 'message': 'ambiguous'}
                ).status_code,
                422,
            )
            self.assertEqual(
                c.get('/trips/00000000-0000-4000-8000-000000000000').status_code, 404
            )

    def test_failure_and_retry(self):
        self.p.fail = True
        with self.client() as c:
            r = self.start(c)
            self.assertEqual(r['status'], 'failed')
            self.p.fail = False
            self.assertEqual(self.resume(c, r, 'retry')['status'], 'review')
