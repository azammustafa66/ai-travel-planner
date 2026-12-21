"""Connect trip IDs and API decisions to persisted LangGraph runs."""

from threading import Lock

from fastapi import HTTPException
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command
from langsmith import tracing_context
from pydantic import ValidationError

from app.graph.workflow import build_graph
from app.services.providers import ProviderError

ACTIONS = {
    'clarify': ['clarify'],
    'choose_destination': ['choose', 'revise'],
    'review': ['approve', 'revise'],
    'needs_changes': ['revise'],
    'failed': ['retry'],
    'complete': [],
}


class Trips:
    """Serialize updates to each trip while allowing unrelated trips to run together."""

    def __init__(self, provider, saver, trace_client):
        self.graph = build_graph(provider, saver)
        self.settings = provider.settings
        self.trace_client = trace_client
        self.lock = Lock()
        self.active = set()

    @staticmethod
    def config(key: str) -> RunnableConfig:
        return {'configurable': {'thread_id': key}, 'recursion_limit': 80}

    def read(self, key, *, before_resume=False):
        """Return the public snapshot without raw provider errors or page excerpts."""
        snapshot = self.graph.get_state(self.config(key))
        if not snapshot.config or not snapshot.values:
            raise HTTPException(404, 'Unknown trip')
        checkpoint = snapshot.config.get('configurable', {}).get('checkpoint_id')
        if not checkpoint:
            raise HTTPException(409, 'Trip checkpoint unavailable')
        state = snapshot.values
        status = state.get('status', 'running')
        issues = state.get('issues', [])
        errors = [t.error for t in snapshot.tasks if t.error]
        if errors:
            status = 'failed'
            issues = [
                'Research failed. Check provider configuration, quota and connectivity, then retry.'
            ]
        elif snapshot.next and not snapshot.interrupts:
            # Pending work without a human pause can outlive a crashed process.
            # A new resume request already holds the slot for this trip, so its
            # own presence in active cannot prove the previous run is still alive.
            with self.lock:
                status = (
                    'running' if key in self.active and not before_resume else 'failed'
                )
            if status == 'failed':
                issues = ['Run interrupted. Retry to resume from the saved checkpoint.']
        return {
            'id': key,
            'checkpoint': checkpoint,
            'status': status,
            'actions': ACTIONS.get(status, []),
            'issues': issues,
            'trip': state.get('trip'),
            'options': state.get('options', []),
            'report': state.get('report'),
            'corrections': state.get('corrections', 0),
            'research': {
                k: {
                    field: value
                    for field, value in state[k].items()
                    if field != 'excerpts'
                }
                for k in ('discovery', 'hotels', 'activities', 'transport')
                if state.get(k)
            },
        }

    def run(self, key, initial=None, action=None):
        """Start or resume a trip and return its next decision, failure or report."""
        with self.lock:
            if key in self.active:
                raise HTTPException(409, 'Trip is already running')
            self.active.add(key)
        try:
            value = initial
            if action:
                old = self.read(key, before_resume=True)
                if action['checkpoint'] != old['checkpoint']:
                    raise HTTPException(409, 'Stale checkpoint. Reload the trip.')
                if action['action'] not in old['actions']:
                    raise HTTPException(409, 'Invalid action for current trip status')
                if action['action'] == 'choose' and action['choice'] >= len(
                    old['options']
                ):
                    raise HTTPException(422, 'Unknown destination index')
                # None retries unfinished work. A resume command supplies the
                # value returned by interrupt() in the human decision node.
                value = None if action['action'] == 'retry' else Command(resume=action)
            with tracing_context(
                enabled=self.settings.langsmith_tracing,
                client=self.trace_client,
                project_name=self.settings.langsmith_project,
            ):
                try:
                    self.graph.invoke(value, self.config(key))
                except (ProviderError, ValidationError):
                    # LangGraph saved the failed node. Never return raw provider errors.
                    pass
        finally:
            with self.lock:
                self.active.discard(key)
        return self.read(key)
