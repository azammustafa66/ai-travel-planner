"""Offline example using the real HTTP routes and fictional upstream responses."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.services.providers import Providers

TRIP = {
    'origin': 'Bangalore',
    'duration_days': 2,
    'travelers': 2,
    'budget': '18000',
    'currency': 'INR',
    'interests': ['history'],
}
PROMPT = (
    'Two days from Bangalore for two travelers. INR 18000 total, interested in history.'
)
STAMP = '2025-04-01T10:00:00Z'


def fixture(role):
    if role == 'Extraction':
        return {'details': TRIP, 'missing': []}
    if role == 'Draft':
        return {
            'hotel': 0,
            'transport': 0,
            'daily_food': 1200,
            'daily_extras': 350,
            'days': [
                {
                    'day': 1,
                    'summary': 'Check in and visit the maritime exhibit.',
                    'visits': [{'start': '15:00', 'activity': 0}],
                },
                {
                    'day': 2,
                    'summary': 'Breakfast and return train to Bangalore.',
                    'visits': [],
                },
            ],
        }
    if role == 'Review':
        return {'issues': []}
    source = [f'https://example.org/{role}']
    fields = {'sources': source, 'researched_at': STAMP, 'currency': 'INR'}
    if role == 'Destinations':
        option = {
            'name': 'Goa',
            'country': 'India',
            'currency': 'INR',
            'description': 'A coastal history break.',
            'highlights': ['Maritime exhibit'],
            'recommendation_reason': 'History and a trip within budget.',
            'best_time_to_visit': 'Winter',
            'estimated_cost': 12000,
            'interest_score': 90,
            'season_score': 50,
            'style_score': 50,
            'ideal_days': 2,
            'sources': source,
        }
    elif role == 'Hotels':
        option = fields | {
            'name': 'Example Inn',
            'location': 'Goa',
            'accommodation_type': 'hotel',
            'min_price_per_night': 2800,
            'max_price_per_night': 3500,
            'taxes_included': True,
        }
    elif role == 'Transport':
        leg = fields | {
            'transport_mode': 'train',
            'duration_minutes': 420,
            'min_price': 1500,
            'max_price': 2200,
        }
        option = {
            'outbound': {'legs': [leg | {'origin': 'Bangalore', 'destination': 'Goa'}]},
            'inbound': {'legs': [leg | {'origin': 'Goa', 'destination': 'Bangalore'}]},
        }
    elif role == 'Activities':
        option = fields | {
            'name': 'Maritime exhibit',
            'location': 'Goa',
            'category': 'museum',
            'duration_minutes': 90,
            'currency': 'USD',
            'min_price': 6,
            'max_price': 8,
            'description': 'A fictional harbor history collection.',
            'weather_dependent': False,
            'opening_hours': [
                {'weekdays': list(range(7)), 'opens': '10:00', 'closes': '18:00'}
            ],
        }
    else:
        raise AssertionError(role)
    return {'items': [option], 'sufficient': True, 'limitations': []}


def upstream(request):
    host = request.url.host
    if host == 'api.frankfurter.dev':
        return httpx.Response(
            200, json={'base': 'USD', 'quote': 'INR', 'rate': 80, 'date': '2025-04-01'}
        )
    body = json.loads(request.content)
    if host == 'api.firecrawl.dev':
        role = {
            'accommodation': 'Hotels',
            'things': 'Activities',
            'return': 'Transport',
            'best': 'Destinations',
        }[body['query'].split()[0]]
        page = {
            'title': 'Fictional ' + role,
            'url': 'https://example.org/' + role,
            'markdown': json.dumps(fixture(role)),
        }
        return httpx.Response(200, json={'success': True, 'data': {'web': [page]}})
    if host == 'generativelanguage.googleapis.com':
        prompt = body['systemInstruction']['parts'][0]['text']
        schema = json.loads(prompt.split('\n')[-1])
        response = fixture(schema['title'])
        return httpx.Response(
            200,
            json={
                'candidates': [{'content': {'parts': [{'text': json.dumps(response)}]}}]
            },
        )
    raise AssertionError(f'Unexpected destination {host}')


def walkthrough(path):
    settings = Settings.load(
        env_file=None,
        gemini_api_key='demo',
        firecrawl_api_key='demo',
        langsmith_tracing=False,
    )
    with httpx.Client(transport=httpx.MockTransport(upstream)) as http:
        provider = Providers(settings, http)
        with TestClient(create_app(providers=provider, db_path=path)) as client:
            response = client.post('/trips', json={'message': PROMPT})
            response.raise_for_status()
            states = [response.json()]
        # Resume from the SQLite checkpoint in a new application instance.
        with TestClient(create_app(providers=provider, db_path=path)) as client:
            for action in [{'action': 'choose', 'choice': 0}, {'action': 'approve'}]:
                current = states[-1]
                response = client.post(
                    f'/trips/{current["id"]}/resume',
                    json=action | {'checkpoint': current['checkpoint']},
                )
                response.raise_for_status()
                states.append(response.json())
        return states


if __name__ == '__main__':
    with TemporaryDirectory() as folder:
        steps = walkthrough(Path(folder) / 'demo.db')
    print('Offline demonstration using fictional data')
    print(' → '.join(step['status'] for step in steps))
    print(json.dumps(steps[-1]['report'], indent=2, ensure_ascii=False))
