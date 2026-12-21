import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from tests.test_workflow import KNOWN, TRIP, Fake


class TestQuality(unittest.TestCase):
    def setUp(self):
        self.p = Fake()
        self.calls = {}
        old = self.p.ask

        def capture(task, payload, schema):
            self.calls[schema.__name__] = payload
            return old(task, payload, schema)

        self.p.ask = capture
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.client = self.enterContext(
            TestClient(create_app(providers=self.p, db_path=folder / 'sessions.db'))
        )

    def start(self, trip):
        return self.client.post('/trips', json={'trip': trip}).json()

    def test_review_receives_actual_evidence_not_just_links(self):
        r = self.start(KNOWN)
        self.assertEqual(r['status'], 'review')
        self.assertIn('Evidence', str(self.calls['Review']['evidence']))
        self.assertNotIn('Evidence', str(r['research']))

    def test_discovery_preserves_context_for_follow_up_clarifications(self):
        self.p.results['Destinations'] = []
        result = self.start(TRIP)
        self.assertEqual(result['status'], 'clarify')
        self.client.post(
            '/trips/' + result['id'] + '/resume',
            json={
                'action': 'clarify',
                'checkpoint': result['checkpoint'],
                'message': 'Goa',
            },
        )
        self.assertIn('Bangalore', str(self.calls['Extraction']))

    def test_empty_evidence_is_bounded_and_no_approval_without_evidence(self):
        queries = []

        def empty(query):
            queries.append(query)
            return []

        self.p.search = empty
        result = self.start(KNOWN)
        self.assertEqual(result['status'], 'needs_changes')
        self.assertNotIn('approve', result['actions'])
        self.assertEqual(len(queries), 12)
        self.assertFalse(self.p.calls['Draft'])

    def test_untrusted_model_must_not_add_flexibility_to_plain_request(self):
        original = self.p.ask

        def ask(task, payload, schema):
            if schema.__name__ == 'Extraction':
                return schema(
                    details=KNOWN | {'budget_flexibility_percent': 20}, missing=[]
                )
            return original(task, payload, schema)

        self.p.ask = ask
        r = self.client.post(
            '/trips',
            json={
                'message': 'Goa from Bangalore, 2 days for 2 people. Maximum INR 30000.'
            },
        ).json()
        self.assertEqual(r['trip']['budget_flexibility_percent'], 0)

    def test_options_can_be_replaced_without_choosing_one(self):
        result = self.start(TRIP)
        reply = self.client.post(
            '/trips/' + result['id'] + '/resume',
            json={
                'action': 'revise',
                'checkpoint': result['checkpoint'],
                'trip': KNOWN,
            },
        )
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.json()['status'], 'review')
