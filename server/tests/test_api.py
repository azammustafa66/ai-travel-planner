"""Check the public API without starting a server or using travel services."""

import unittest

from fastapi.testclient import TestClient

from app import main


class TestAPI(unittest.TestCase):
    def setUp(self):
        self.app = main.create_app()
        self.client = self.enterContext(TestClient(self.app))

    def test_factory_creates_independent_apps(self):
        other = main.create_app()
        self.assertIsNot(self.app, other)
        self.assertIsNot(self.app.state, other.state)

    def test_root_identifies_the_application(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['name'], 'AI Travel Planner')
        self.assertEqual(response.json()['version'], self.app.version)

    def test_health_reports_liveness(self):
        response = self.client.get('/health')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status': 'ok'})

    def test_docs_link_to_the_openapi_schema(self):
        page = self.client.get('/docs')
        self.assertEqual(page.status_code, 200)
        self.assertIn('text/html', page.headers['content-type'])
        self.assertIn('/openapi.json', page.text)

        schema = self.client.get('/openapi.json')
        self.assertEqual(schema.status_code, 200)
        for path in ('/', '/health'):
            self.assertIn('get', schema.json()['paths'][path])

    def test_unknown_path_returns_404(self):
        self.assertEqual(self.client.get('/unknown').status_code, 404)
