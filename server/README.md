# AI Travel Planner

FastAPI and LangGraph backend for trip discovery, parallel web research,
budget checks, day-by-day planning and human review. Run locally with one
server process. The API has no authentication or booking actions.

## Local setup

Install uv and Git, then run these commands from `server/`.

```sh
uv sync --locked
uv run --locked python -m scripts.demo
uv run --locked python -m unittest discover -s tests -v
```

The project pins Python 3.12 in `.python-version`. After installing dependencies,
the tests and demo run offline with fake credentials. The demo uses the real
FastAPI routes, LangGraph and temporary SQLite storage. It simulates upstream
HTTP responses and prints a fictional report after a restart and approval.
Follow the [backend walkthrough](docs/backend.md) to trace that report through
the code, check the budget calculation and debug a saved trip.

## How the workflow runs

```mermaid
flowchart TD
  S[Supervisor] -->|Missing details| Q[Ask traveler]
  Q --> S
  S -->|No destination| O[Rank up to three options]
  O --> C[Traveler chooses]
  C --> F[Research in parallel]
  S -->|Known destination| F
  F --> H[Accommodation]
  F --> T[Transportation]
  F --> A[Activities]
  H --> P[Planner and Python checks]
  T --> P
  A --> P
  P --> R[Reviewer]
  R -->|Correction within limit| F
  R --> U[Traveler reviews]
  U -->|Revise| F
  U -->|Approve eligible plan| E[Final report]
```

The research agents use [Firecrawl search and extraction](https://docs.firecrawl.dev/features/search)
and [Gemini](https://ai.google.dev/gemini-api/docs/models). Each agent can issue a
follow-up search when results are incomplete. The backend compares citations
with retrieved URLs and passes short excerpts to the reviewer. This checks
source provenance, but a cited page can still be outdated or misinterpreted.

## Run the API

To use live research, copy `.env.example` to `.env`, fill in the two required
keys and start Uvicorn from this directory. Keep the server on localhost.

```sh
uv run --locked uvicorn app.main:create_app --factory --reload
```

Open [the interactive docs](http://127.0.0.1:8000/docs) to try the endpoints.
Stop the server with Ctrl+C.

| GET path | Response |
| --- | --- |
| `/` | Application name and version |
| `/health` | `{"status":"ok"}` when the API responds. No external service checks |
| `/docs` | Interactive Swagger UI |
| `/openapi.json` | Machine-readable API schema |

The system endpoints above work without credentials. Trip routes return HTTP 503
if provider settings are missing or invalid. Restart after changing `.env`.

| Trip endpoint | Purpose |
| --- | --- |
| `POST /trips` | Start planning and return the first decision or failure |
| `GET /trips/{trip_id}` | Read the latest saved state without starting research |
| `POST /trips/{trip_id}/resume` | Apply one decision using the current checkpoint |

## Walk through a live trip

Requests can use paid provider credits. Each POST waits for the graph to
reach a decision or finish. A research pass can take several minutes.

1. In Swagger UI, expand `POST /trips`, select **Try it out** and submit one
   input form. For natural language, use a body like this one.

```json
{"message":"Plan 3 days from Bangalore for two adults with INR 30000 total. We like beaches. Suggest destinations."}
```

2. Copy the returned `id` into the path of `POST /trips/{trip_id}/resume`.
   Use the latest `checkpoint` from the response with every decision.
   The `actions` array lists the choices currently available.

| Status | Example resume body |
| --- | --- |
| `clarify` | `{"checkpoint":"…","action":"clarify","message":"Two travelers, INR 30000 total."}` |
| `choose_destination` | `{"checkpoint":"…","action":"choose","choice":0}` |
| `review` | `{"checkpoint":"…","action":"approve"}` |
| `review` or `needs_changes` | `{"checkpoint":"…","action":"revise","message":"Find quieter beaches","sections":["activities"]}` |
| `failed` | `{"checkpoint":"…","action":"retry"}` |
| `complete` | The approved itinerary is in `report`. No further action is needed. |

3. Use `GET /trips/{trip_id}` after restarting the app or if a stale
   checkpoint returns HTTP 409. Destination choices and activity indices
   start at zero. A visit's `activity` refers to `report.activities`.

On revision, `sections` may contain `hotels`, `activities` and `transport`.
Omit it to replan using current findings. To change core trip details,
submit a full replacement `trip` instead of a revision message. This also
works at destination selection. Read `issues` when approval is blocked.

## Trip requests

For structured input, send the following body to `POST /trips`. Add
`"destination":"Goa"` inside `trip` to skip discovery.

```json
{
  "trip": {
    "origin": "Bangalore",
    "travelers": 2,
    "duration_days": 5,
    "budget": "30000.50",
    "currency": "INR",
    "interests": ["beaches", "food"]
  }
}
```

- Omit `destination` to request suggestions.
- Supply both `start_date` and `end_date` as YYYY-MM-DD, or supply only
  `duration_days` with an optional `travel_month` such as YYYY-MM or February 2030.
  Exact dates count both arrival and departure. If also present, the duration
  must agree with the dates and the preferred month must match the start date.
- The positive decimal budget covers all travelers together. Validation checks
  the currency code locally and preserves the amount. The budget step requests
  dated [Frankfurter rates](https://frankfurter.dev/) when currencies differ.
  Rates are cached for one hour and recorded in the report.
- `budget_flexibility_percent` accepts the integers 0, 5, 10 or 20. It defaults
  to 0. A group budget of ₹30,000 with 10% flexibility permits estimates up to
  and including ₹33,000. The original budget stays at ₹30,000.
  `TravelRequest.is_within_budget()` requires estimates in the request currency.
- Optional `travel_style` values are `budget`, `mid_range` and `luxury`.
  Optional `accommodation_type` values are `hotel`, `hostel`, `resort`, `homestay`
  and `apartment`.

## Destination recommendations

`app.models.destination.Destination` represents one scored recommendation.
Its estimated cost covers the entire group in the stated currency. Each
recommendation needs a reason, at least one highlight and at least one
HTTP or HTTPS source. Validation checks URL format only.

The model accepts a numeric match score from 0 to 100, including fractional
scores. Ranking excludes estimates above the cap.
The agreed weights for eligible destinations are 30% budget compatibility,
30% interests, 15% trip duration, 15% season and 10% travel style.
Python assigns full budget points up to the original budget and scales them
by budget divided by estimate for permitted overages. Duration fit is the
shorter duration divided by the longer. Gemini assesses the other factors.

## Itinerary and cost assumptions

- Group estimates include one fewer hotel night than trip days, round-trip
  travel, scheduled visits, food and daily extras. A day trip skips hotels.
  The upper estimate must be within the permitted cap before approval.
- Activity windows use local time with Monday as 0. The scheduler checks visit
  duration, overlap, opening hours, arrival and return times when known.
  With flexible dates, verify actual weekday availability before travel.
- Age restrictions, accessibility, weather dependence and physical difficulty
  are recorded when available. Missing data means unknown. Confirm requirements
  with operators before making reservations.

## Accommodation research

`app.models.accommodation.Accommodation` stores a price range for one night
in a single currency. Both amounts must be positive. For a single observed
rate, enter the same amount in `min_price_per_night` and `max_price_per_night`.

- Include at least one HTTP or HTTPS source and a past `researched_at`
  timestamp with a UTC offset.
- The model can store a `verified_quote`, but the web research agents always
  label prices as `estimated`. A booking link alone cannot confirm availability.
- Omit unknown ratings, review counts and tax details. Ratings use a 0–5
  scale. A null `taxes_included` means unknown, while false means excluded.

## Multimodal journeys

`app.models.transportation.Journey` connects one or more `TransportLeg`
objects in travel order. Use consistent place names or codes at each
connection. Matching ignores case and surrounding whitespace. A change of
airport or terminal needs a connecting leg.

- For scheduled legs, include both departure and arrival dates and times
  with UTC offsets. For flexible legs, supply just `duration_minutes`.
  Unscheduled connections must fit between the surrounding scheduled legs.
- `Journey.duration_minutes` includes waits. `transfer_minutes` is the time
  spent between legs. On a multileg journey, both are unknown if the first
  departure or final arrival is missing. These checks detect overlaps but
  do not enforce airport-specific check-in or transfer times.
- Each leg's `min_price` and `max_price` cover the whole group. Zero is valid
  for free transfers. `cost_by_currency` returns the summed low and high
  estimates separately for each currency. No conversion is applied.
- As with accommodation, record the research timestamp and source URLs.
  The price status defaults to `estimated`.

## Configuration

For local development, copy `server/.env.example` to `server/.env`.
Keep real keys in `.env` or the process environment. Environment variables
override values from the file.

| Variable | When to set it |
| --- | --- |
| `GEMINI_API_KEY` | Required when loading settings |
| `FIRECRAWL_API_KEY` | Required when loading settings |
| `LANGSMITH_TRACING` | Defaults to `false`. Set to `true` to opt in |
| `LANGSMITH_API_KEY` | Required when tracing is enabled. Otherwise omit it |
| `LANGSMITH_PROJECT` | Defaults to `ai-travel-planner` |
| `GEMINI_MODEL` | Defaults to `gemini-3.5-flash-lite`. Choose a model available to your account |
| `RESEARCH_ROUNDS` | Up to 3 searches by each specialist per pass by default, configurable from 1 to 5 |
| `RESULTS_PER_SEARCH` | Default 3, configurable from 1 to 8 |
| `REVIEW_ROUNDS` | Default 2 automatic corrections per user decision, configurable from 0 to 4 |

Calling `Settings.load()` from `app.config` validates these values locally.
It rejects blank keys and masks keys in text and JSON output. It does
not contact the providers to check credentials or send traces.

Trip requests send trip details to Gemini and search queries to Firecrawl.
Optional LangSmith tracing hides run inputs and outputs. Keep credentials
out of trip messages. SQLite stores local trip details, decisions and research
excerpts in `data/trips.db`. Protect the database and trip IDs. The local
API has no account isolation. Do not expose it publicly.

Research limits apply per pass. Corrections, manual revisions and retries
can incur more requests. Transient HTTP failures retry up to twice. Invalid
Gemini output gets one additional generation attempt.

## Development

Start each change with a test. Run it and confirm the expected failure,
implement the smallest change that passes, then refactor and rerun the suite.

Ruff formats Python strings with single quotes. Docstrings use triple double
quotes and JSON examples use the double quotes required by JSON.
Run `uv run --locked ruff format app scripts tests` to apply formatting.

```sh
uv run --locked pyright
uv run --locked ruff check app scripts tests
uv run --locked ruff format --check app scripts tests
```
