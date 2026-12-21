"""Trip commands, human decisions and checkpoint reads."""

from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.agents.reviewer import Section
from app.graph.workflow import initial_state
from app.models.budget import BudgetBreakdown
from app.models.destination import Destination
from app.models.itinerary import Itinerary
from app.models.travel import TravelRequest

router = APIRouter(prefix='/trips', tags=['Trip planning'])
Message = Annotated[str, Field(min_length=1, max_length=4000)]


class RankedDestination(Destination):
    budget_comparison: BudgetBreakdown


class TripResult(BaseModel):
    """Snapshot of a trip. Use its checkpoint and offered actions for the next request.

    A report can be a draft. Only a complete trip has received traveler approval.
    """

    id: UUID
    checkpoint: str
    status: Literal[
        'running',
        'clarify',
        'choose_destination',
        'review',
        'needs_changes',
        'failed',
        'complete',
    ]
    actions: list[str]
    issues: list[str]
    trip: dict | None
    options: list[RankedDestination]
    report: Itinerary | None
    corrections: int
    research: dict


class Start(BaseModel):
    """Supply a structured trip or a natural-language message, one at a time."""

    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    trip: TravelRequest | None = None
    message: Message | None = None

    @model_validator(mode='after')
    def choose_input(self) -> Self:
        if (self.trip is None) == (self.message is None):
            raise ValueError('Provide either trip or message')
        return self


class Resume(BaseModel):
    """Send one decision with the latest checkpoint.

    For choose, use a zero-based index into options. For revise, supply a
    replacement trip or a message with optional sections to research again.
    Approval and retry need only the action and checkpoint.
    """

    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    action: Literal['choose', 'clarify', 'approve', 'revise', 'retry']
    checkpoint: str = Field(min_length=1, max_length=100)
    choice: int | None = Field(default=None, ge=0, strict=True)
    message: Message | None = None
    trip: TravelRequest | None = None
    sections: list[Section] = Field(default_factory=list, max_length=3)

    @model_validator(mode='after')
    def check_action(self) -> Self:
        if (self.choice is not None) != (self.action == 'choose'):
            raise ValueError('Only choose requires a zero-based choice')
        if self.action in ('clarify', 'revise'):
            if (self.trip is None) == (self.message is None):
                raise ValueError('Supply a message or a replacement trip')
        elif self.trip or self.message:
            raise ValueError('Unexpected input for this action')
        if self.sections and (self.action != 'revise' or self.trip):
            raise ValueError('Sections apply to revision messages only')
        return self


def service(request):
    if request.app.state.trips is None:
        raise HTTPException(503, 'Check local provider settings in .env')
    return request.app.state.trips


@router.post('', status_code=201, response_model=TripResult)
def start_trip(payload: Start, request: Request):
    """Start a trip and wait for the next decision.

    Omit the destination to request suggestions. A known destination goes
    straight to research. Keep the returned id to retrieve the trip later.
    """
    messages = [{'role': 'user', 'content': payload.message}] if payload.message else []
    trip = payload.trip.model_dump(mode='json') if payload.trip else None
    return service(request).run(str(uuid4()), initial=initial_state(trip, messages))


@router.get('/{trip_id}', response_model=TripResult)
def get_trip(trip_id: UUID, request: Request):
    """Load the most recent checkpoint, including any decision or report."""
    return service(request).read(str(trip_id))


@router.post('/{trip_id}/resume', response_model=TripResult)
def resume_trip(trip_id: UUID, payload: Resume, request: Request):
    """Continue a saved trip using an action listed in its latest response.

    A stale checkpoint or an unavailable action returns HTTP 409. Fetch the
    trip again before resubmitting so you can review the current report.
    """
    return service(request).run(
        str(trip_id), action=payload.model_dump(mode='json', exclude_none=True)
    )
