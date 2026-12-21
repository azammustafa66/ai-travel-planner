import json
import unittest

import httpx
from pydantic import BaseModel

from app.config import Settings
from app.services.providers import ProviderError, Providers


class Answer(BaseModel):
    text: str


def settings(**extra):
    return Settings.load(
        env_file=None,
        gemini_api_key='fake-gemini',
        firecrawl_api_key='fake-firecrawl',
        langsmith_tracing=False,
        **extra,
    )


class TestProviders(unittest.TestCase):
    def service(self, handler):
        client = self.enterContext(httpx.Client(transport=httpx.MockTransport(handler)))
        return Providers(settings(), client)

    def test_gemini_retries_invalid_json_and_validates(self):
        calls = []

        def handler(request):
            self.assertNotIn('fake-gemini', str(request.url))
            self.assertEqual(request.headers['x-goog-api-key'], 'fake-gemini')
            calls.append(json.loads(request.content))
            content = '{"text":"valid"}' if len(calls) > 1 else '{}'
            return httpx.Response(
                200, json={'candidates': [{'content': {'parts': [{'text': content}]}}]}
            )

        self.assertEqual(self.service(handler).ask('extract', {}, Answer).text, 'valid')
        self.assertEqual(len(calls), 2)

    def test_firecrawl_bounded_extraction_and_citations(self):
        def handler(req):
            self.assertEqual(req.headers['authorization'], 'Bearer fake-firecrawl')
            self.assertIn(
                'markdown', json.loads(req.content)['scrapeOptions']['formats']
            )
            page = {
                'url': 'https://example.org/h',
                'title': 'Hotel',
                'markdown': 'rooms' * 3000,
            }
            return httpx.Response(
                200,
                json={
                    'success': True,
                    'data': {'web': [page, page, {'url': 'invalid'}]},
                },
            )

        pages = self.service(handler).search('Goa')
        self.assertEqual(len(pages), 1)
        self.assertLess(len(pages[0].text), 15000)

    def test_fx_cache_and_direction(self):
        calls = []

        def handler(req):
            calls.append(str(req.url))
            return httpx.Response(
                200,
                json={
                    'date': '2026-01-01',
                    'base': 'USD',
                    'quote': 'INR',
                    'rate': 85.1,
                },
            )

        provider = self.service(handler)
        for _ in range(2):
            self.assertEqual(str(provider.rate('USD', 'INR').rate), '85.1')
        self.assertEqual(len(calls), 1)
        with self.assertRaises(ProviderError):
            provider.rate('INR', 'USD')

    def test_error_does_not_echo_credentials(self):
        p = self.service(lambda req: httpx.Response(401, text='fake-firecrawl'))
        with self.assertRaises(ProviderError) as caught:
            p.search('Goa')
        self.assertNotIn('fake-firecrawl', str(caught.exception))

    def test_limits(self):
        for field in ['research_rounds', 'results_per_search', 'review_rounds']:
            with self.assertRaises(ValueError):
                settings(**{field: 999})
