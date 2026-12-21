import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.services.providers import Providers
from tests.test_providers import settings
from tests.test_workflow import DRAFT, HOTEL, KNOWN, LEG, SOURCE, Fake


class TestBoundaries(unittest.TestCase):
    def setUp(self):
        self.db = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'trips.db'
        self.p = Fake()

    def test_flat_firecrawl_response(self):
        def handler(request):
            return httpx.Response(
                200,
                json={
                    'success': True,
                    'data': [
                        {
                            'metadata': {
                                'sourceURL': SOURCE,
                                'title': 'A page',
                                'statusCode': 200,
                            },
                            'markdown': 'useful',
                        },
                        {
                            'url': 'https://example.org/no',
                            'markdown': 'fail',
                            'metadata': {'statusCode': 403},
                        },
                    ],
                },
            )

        http = self.enterContext(httpx.Client(transport=httpx.MockTransport(handler)))
        pages = Providers(settings(), http).search('test')
        self.assertEqual([str(page.url) for page in pages], [SOURCE])

    def test_day_trip_uses_no_hotel(self):
        old = self.p.ask

        def ask(task, payload, schema):
            if schema.__name__ == 'Draft':
                return schema.model_validate(
                    DRAFT | {'hotel': None, 'days': DRAFT['days'][:1]}
                )
            return old(task, payload, schema)

        self.p.ask = ask
        with TestClient(create_app(providers=self.p, db_path=self.db)) as c:
            result = c.post(
                '/trips', json={'trip': KNOWN | {'duration_days': 1}}
            ).json()
            self.assertEqual(result['status'], 'review')
            self.assertIsNone(result['report']['accommodation'])
            self.assertFalse(self.p.calls['Hotels'])

    def test_reject_activity_before_arrival(self):
        def scheduled(depart, arrive, reverse=False):
            leg = LEG | {
                'departure_time': depart,
                'arrival_time': arrive,
                'duration_minutes': None,
            }
            if reverse:
                leg.update(origin='Goa', destination='Bangalore')
            return {'legs': [leg]}

        self.p.results['Transport'] = [
            {
                'outbound': scheduled('2030-01-07T09:00:00Z', '2030-01-07T12:00:00Z'),
                'inbound': scheduled(
                    '2030-01-08T12:00:00Z', '2030-01-08T16:00:00Z', True
                ),
            }
        ]
        trip = KNOWN | {'start_date': '2030-01-07', 'end_date': '2030-01-08'}
        with TestClient(create_app(providers=self.p, db_path=self.db)) as c:
            result = c.post('/trips', json={'trip': trip}).json()
            self.assertEqual(result['status'], 'needs_changes')
            self.assertIn('arrival', str(result['issues']))

    def test_unconfigured_app_has_docs_and_explains_missing_config(self):
        with (
            patch.dict('os.environ', {}, clear=True),
            patch(
                'app.main.Settings.load',
                side_effect=lambda: Settings.model_validate({'_env_file': None}),
            ),
            TestClient(create_app(db_path=self.db)) as c,
        ):
            self.assertEqual(c.get('/docs').status_code, 200)
            self.assertEqual(c.post('/trips', json={'trip': KNOWN}).status_code, 503)

    def test_provider_cannot_upgrade_estimate_or_add_booking_link(self):
        self.p.results['Hotels'] = [
            HOTEL
            | {
                'price_status': 'verified_quote',
                'booking_url': 'https://madeup.example',
            }
        ]
        with TestClient(create_app(providers=self.p, db_path=self.db)) as c:
            report = c.post('/trips', json={'trip': KNOWN}).json()['report']
            self.assertEqual(report['accommodation']['price_status'], 'estimated')
            self.assertIsNone(report['accommodation']['booking_url'])

    def test_recover_after_process_stops_before_next_node(self):
        app = create_app(providers=self.p, db_path=self.db)
        with TestClient(app):
            import uuid

            from app.graph.workflow import initial_state

            key = str(uuid.uuid4())
            api = app.state.trips
            api.graph.invoke(
                initial_state(KNOWN, []), api.config(key), interrupt_before=['planner']
            )
        with TestClient(create_app(providers=self.p, db_path=self.db)) as c:
            record = c.get('/trips/' + key).json()
            self.assertEqual(record['status'], 'failed')
            response = c.post(
                '/trips/' + key + '/resume',
                json={'action': 'retry', 'checkpoint': record['checkpoint']},
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['status'], 'review')

    def test_api_docs_explain_trip_responses(self):
        doc = create_app().openapi()
        schema = doc['paths']['/trips']['post']['responses']['201']['content'][
            'application/json'
        ]['schema']
        self.assertIn('$ref', schema)
