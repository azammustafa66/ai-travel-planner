# AI Travel Planner architecture

Wandor is a multi-agent travel research assistant. It accepts trip details
or a plain-language request, researches destinations, hotels, transport and
activities, then assembles an itinerary within the traveler's group budget.
The traveler makes the final choices and approves the plan.

## System overview

```mermaid
flowchart LR
    User["Traveler"] <--> UI["React + TypeScript"]
    UI <--> |"/api/trips"| Proxy["Nginx or Vite proxy"]
    Proxy <--> |"/trips"| API["FastAPI"]
    API <--> Graph["LangGraph workflow"]
    Graph <--> SQLite[("SQLite checkpoints")]
    Graph --> Providers["Provider clients"]
    Providers <--> Gemini["Gemini"]
    Providers <--> Firecrawl["Firecrawl"]
    Providers <--> Frankfurter["Frankfurter exchange rates"]
    Graph -.-> LangSmith["LangSmith (optional)"]
```

The browser sends requests to the client's own origin. In development, Vite
forwards them to FastAPI. In a Docker deployment, Nginx forwards them to the
backend selected by `PLANNER_SERVER`. Both proxies remove the `/api` prefix.
FastAPI owns the workflow, provider credentials and saved trip data.

## Repository structure

```text
ai-travel-planner/
├── client/
│   ├── src/            # React screens, API types and sample itinerary
│   ├── public/         # Local visual assets
│   ├── tests/          # Unit tests for requests and decisions
│   ├── e2e/            # Browser and API integration tests
│   ├── Dockerfile
│   └── nginx.conf.template
├── server/
│   ├── app/
│   │   ├── api/        # HTTP endpoints and request validation
│   │   ├── agents/     # Research, ranking, planning and review
│   │   ├── graph/      # Workflow and shared state
│   │   ├── models/     # Typed travel data and Python validation
│   │   └── services/   # Trip lifecycle and provider calls
│   ├── data/           # Local SQLite storage
│   ├── scripts/        # Offline workflow demos
│   ├── tests/          # Backend tests with simulated providers
│   ├── pyproject.toml
│   ├── uv.lock
│   └── Dockerfile
├── scripts/
│   └── docker-smoke.sh
├── ARCHITECTURE.md
└── README.md
```

## Why several agents?

LangGraph coordinates a fixed workflow of specialist roles. Each role has a
focused task and uses validated structured responses from Gemini. The
specialists share trip constraints through the graph state.

| Role | Responsibility | Implementation |
| --- | --- | --- |
| Supervisor | Extract and validate user details, request missing information, and decide whether destination discovery is needed. | [workflow.py](server/app/graph/workflow.py) |
| Destination discovery | Research candidate destinations, rank them against preferences, and check estimated group costs. | [research.py](server/app/agents/research.py), [supervisor.py](server/app/agents/supervisor.py) |
| Hotel researcher | Find accommodation evidence and price estimates. | [research.py](server/app/agents/research.py) |
| Transport researcher | Find outbound and return travel options. | [research.py](server/app/agents/research.py) |
| Activity researcher | Find places to visit, costs and opening hours. | [research.py](server/app/agents/research.py) |
| Planner | Turn the findings into a schedule and compute the budget. | [planner.py](server/app/agents/planner.py) |
| Reviewer | Assess the draft and request limited corrections when needed. | [reviewer.py](server/app/agents/reviewer.py) |

## Agent workflow

```mermaid
flowchart TD
    Start["Trip details or natural-language request"] --> Supervise["Supervisor"]
    Supervise -->|Missing details| Clarify["Ask traveler"]
    Clarify -->|Answer| Supervise
    Supervise -->|Destination unspecified| Discover["Discover and rank destinations"]
    Discover -->|No suitable options| Clarify
    Discover -->|Options available| Choose["Traveler chooses destination"]
    Supervise -->|Destination known| Dispatch["Dispatch research"]
    Choose --> Dispatch
    Choose -->|Revise constraints| Supervise
    Dispatch --> H["Hotels"]
    Dispatch --> T["Transport"]
    Dispatch --> A["Activities"]
    H --> Plan["Plan itinerary and calculate costs"]
    T --> Plan
    A --> Plan
    Plan --> Review["Reviewer"]
    Review -->|Issues and corrections remain| Dispatch
    Review -->|Unresolved issues| Changes["Traveler revises"]
    Review -->|Draft eligible for approval| Decision["Traveler reviews"]
    Changes -->|Feedback| Dispatch
    Changes -->|Replacement trip| Supervise
    Decision -->|Feedback| Dispatch
    Decision -->|Replacement trip| Supervise
    Decision -->|Approve| Complete["Approved itinerary"]
```

The three research nodes run in parallel and the planner waits for their
results. Each research pass can issue a bounded number of follow-up searches.
Results must cite retrieved sources. Python checks dates, travel connections,
activity timing, opening hours and group costs. The reviewer can request
corrections until the configured limit is reached.

The graph pauses at human decisions and saves its state. A revision can reuse
previous research or refresh selected sections. A replacement trip invalidates
previous findings.

## API and state

| Method | FastAPI path | Purpose |
| --- | --- | --- |
| GET | `/health` | Check whether the API responds without using provider credits. |
| POST | `/trips` | Start a trip with either structured details or a message. |
| GET | `/trips/{trip_id}` | Load the latest saved snapshot. |
| POST | `/trips/{trip_id}/resume` | Apply a traveler decision at the current checkpoint. |

Every trip response includes an ID, checkpoint, status, allowed actions,
issues, destination options and an optional itinerary report. The frontend
uses the allowed actions to render the next decision.

| Status | Available action |
| --- | --- |
| `running` | Reload the current snapshot. |
| `clarify` | Supply the missing details. |
| `choose_destination` | Choose or revise destination constraints. |
| `review` | Approve or request revisions. |
| `needs_changes` | Request revisions. |
| `failed` | Retry saved work. |
| `complete` | Read the approved itinerary. |

The trip ID identifies a LangGraph thread. The checkpoint identifies its latest
version. When applying a decision, FastAPI requires the current checkpoint and
rejects stale decisions with HTTP 409. See [trips.py](server/app/api/trips.py)
for the request and response models.

## Storage and configuration

- LangGraph's SQLite checkpointer stores messages, validated trip constraints,
  research findings, issues and draft reports in `server/data/trips.db`
  locally or `/app/data/trips.db` in Docker.
- The browser keeps trip IDs and labels in local storage for **My trips**.
  The server holds the full trip data.
- The server reads Gemini and Firecrawl keys from environment variables or
  `server/.env`. Configuration and research limits are described in
  [the environment template](server/.env.example).
- Optional LangSmith tracing helps inspect workflow execution, with model
  inputs and outputs hidden in the configured trace client.

## Independent deployment

```mermaid
flowchart LR
    Browser["Browser"] --> |HTTPS| Client["Client host or container<br/>Nginx + compiled React"]
    Client --> |"HTTP or HTTPS API"| Server["Separate server host or container<br/>Uvicorn + FastAPI + LangGraph"]
    Server --> Disk[("Persistent /app/data")]
    Server --> Internet["Research and model providers"]
```

| Setting | Client | Server |
| --- | --- | --- |
| Dockerfile | [client/Dockerfile](client/Dockerfile) | [server/Dockerfile](server/Dockerfile) |
| Build context | `client/` | `server/` |
| Build dependencies | Node.js 24 and npm lockfile | Python 3.12 and uv lockfile |
| Runtime | Unprivileged Nginx, static React assets | Uvicorn with one worker |
| Default port | 8080 | 8000 |
| Configurable port | `PORT` | `PORT` |
| Service configuration | `PLANNER_SERVER` pointing to the backend origin | Provider keys, research limits, optional LangSmith |
| Persistence | Browser local storage | Persistent volume mounted at `/app/data` |

Build and deploy the two images independently. The client needs the server's
reachable origin at runtime. For example, use
`PLANNER_SERVER=https://api.example.com`. The backend can be a private
service reachable from the client container. Keep its SQLite volume attached
when updating the server image.

The current backend uses an in-process lock for concurrent decisions and a
local SQLite database, so it should run as one replica with one Uvicorn
worker. The API currently has no authentication. Restrict access to trusted
users before enabling paid research on a network. The app produces estimated
itineraries and does not make reservations.

## Verification and further reading

- [Setup and Docker commands](README.md)
- [Backend walkthrough and example budget](server/docs/backend.md)
- [Backend API and configuration guide](server/README.md)
- [Client design and tests](client/README.md)

The offline server demo exercises the real workflow with fictional provider
responses. Frontend tests cover request formatting, traveler decisions and
browser interactions. The Docker smoke checks verify independent builds,
the Nginx proxy, missing-credential behavior and persistent SQLite storage.
