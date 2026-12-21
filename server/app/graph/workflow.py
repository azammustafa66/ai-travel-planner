"""Route each trip through research, validation and explicit traveler decisions."""

import re
from datetime import date
from functools import partial

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import BaseModel, ValidationError

from app.agents.planner import plan
from app.agents.research import SECTIONS, research, specialist
from app.agents.reviewer import review
from app.graph.state import TripState
from app.models.travel import TravelRequest


class Extraction(BaseModel):
    details: dict
    missing: list[str]


def supervise(state, provider):
    """Validate both input paths before choosing discovery or direct research."""
    raw = state.get('trip') or {}
    if not raw:
        answer = provider.ask(
            'Extract the latest user trip details into details following the provided trip_schema. '
            'Return only stated information. Use ISO dates. Budget covers all travelers. '
            'Never assume permission to exceed a budget. Use budget_flexibility_percent only if explicitly specified. '
            'A destination is optional. Ask only for missing required details, ambiguous amounts and dates using missing.',
            {
                'messages': state['messages'],
                'today': date.today(),
                'trip_schema': TravelRequest.model_json_schema(),
            },
            Extraction,
        )
        raw = answer.details.copy()
        # Never grant budget headroom based solely on an inferred number.
        percent = raw.get('budget_flexibility_percent')
        if percent and not any(
            re.search(
                rf'(?<![\d.]){re.escape(str(percent))}\s*(?:%|percent\b)',
                str(m['content']),
                re.IGNORECASE,
            )
            or (
                isinstance(m['content'], dict)
                and m['content'].get('budget_flexibility_percent') == percent
            )
            for m in state['messages']
            if m['role'] == 'user'
        ):
            raw['budget_flexibility_percent'] = 0
        if answer.missing:
            return {'issues': answer.missing, 'status': 'clarify'}
    try:
        trip = TravelRequest.model_validate(raw)
    except ValidationError as exc:
        errors = [' '.join(map(str, e['loc'])) + ' ' + e['msg'] for e in exc.errors()]
        return {'issues': errors, 'status': 'clarify'}
    return {
        'trip': trip.model_dump(mode='json'),
        'issues': [],
        'sections': list(SECTIONS),
        'status': 'research' if trip.destination else 'discover',
        'corrections': 0,
    }


def discover(state, provider):
    """Offer ranked destinations or ask for revised constraints if none qualify."""
    results = research('destinations', state, provider)
    return {
        'discovery': results,
        'options': results['items'],
        'status': 'choose_destination' if results['items'] else 'clarify',
        'issues': []
        if results['items']
        else ['No supported destination fits. Specify one or adjust your trip.'],
    }


def wait_for_user(state):
    """Apply one decision and return only the fields that should change."""
    # No side effects before interrupt. LangGraph replays this node on resume.
    action = interrupt({'status': state['status'], 'issues': state['issues']})
    kind = action['action']
    if kind == 'approve':
        return {'status': 'complete'}
    if kind == 'choose':
        name = state['options'][action['choice']]['name']
        return {
            'trip': state['trip'] | {'destination': name},
            'status': 'research',
            'messages': state['messages'] + [{'role': 'user', 'content': name}],
        }
    messages = list(state['messages'])
    if state['status'] in ('choose_destination', 'clarify') and state.get('trip'):
        messages.append({'role': 'user', 'content': state['trip']})
    if state['issues']:
        messages.append({'role': 'assistant', 'content': state['issues']})
    if action.get('message'):
        messages.append({'role': 'user', 'content': action['message']})
    # A replacement trip invalidates prior research. A revision message can
    # reuse the previous findings and refresh only the requested sections.
    if (
        kind == 'clarify'
        or action.get('trip')
        or state['status'] == 'choose_destination'
    ):
        return initial_state(action.get('trip'), messages)
    return {
        'messages': messages,
        'feedback': action['message'],
        'sections': action.get('sections', []),
        'issues': [],
        'status': 'research',
        'corrections': 0,
    }


def initial_state(trip, messages):
    """Reset findings and counters while retaining the conversation for clarification."""
    return {
        'trip': trip or {},
        'messages': messages,
        'options': [],
        'discovery': {},
        'hotels': {},
        'transport': {},
        'activities': {},
        'status': 'intake',
        'issues': [],
        'report': None,
        'corrections': 0,
        'feedback': '',
        'sections': list(SECTIONS),
    }


def build_graph(provider, saver):
    """Compile the workflow with a shared provider client and checkpoint store."""
    graph = StateGraph(TripState)
    graph.add_node('supervisor', partial(supervise, provider=provider))
    graph.add_node('discover', partial(discover, provider=provider))
    graph.add_node('dispatch', lambda state: {'status': 'research'})
    graph.add_node('planner', partial(plan, provider=provider))
    graph.add_node('reviewer', partial(review, provider=provider))
    graph.add_node('human', wait_for_user)
    graph.add_edge(START, 'supervisor')
    graph.add_conditional_edges(
        'supervisor',
        lambda s: s['status'],
        {'clarify': 'human', 'discover': 'discover', 'research': 'dispatch'},
    )
    graph.add_edge('discover', 'human')
    workers = []
    for section in SECTIONS:
        name = 'research_' + section
        graph.add_node(name, specialist(section, provider))
        graph.add_edge('dispatch', name)
        workers.append(name)
    # One edge from the full list makes the planner wait for all three results.
    graph.add_edge(workers, 'planner')
    graph.add_edge('planner', 'reviewer')
    graph.add_conditional_edges(
        'reviewer',
        lambda s: 'dispatch' if s['status'] == 'correcting' else 'human',
        ['dispatch', 'human'],
    )
    graph.add_conditional_edges(
        'human',
        lambda s: s['status'],
        {'complete': END, 'research': 'dispatch', 'intake': 'supervisor'},
    )
    return graph.compile(checkpointer=saver)
