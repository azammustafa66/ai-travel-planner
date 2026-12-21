# Travel planner client

See the [project guide](../README.md) for setup. Use Node.js 24 and npm.
The development and preview servers forward `/api` requests to FastAPI on
port 8000. Override `PLANNER_SERVER` when starting Vite to point to another
local server. A static deployment needs a reverse proxy that removes the
`/api` prefix before forwarding requests.

## How it works

- [TripForm](src/TripForm.tsx) captures trip details or a single message.
  A flexible trip uses a duration and an optional travel month.
  Exact dates include the departure and return days.
- [planner.ts](src/planner.ts) formats API requests and costs. A decision
  carries the checkpoint from the last response. Reload a trip after a
  conflict so you can review the latest plan before acting.
- [main.tsx](src/main.tsx) tracks the active request. **My trips** uses local
  storage for trip IDs and labels. The server keeps the full trip in SQLite.
  Clearing browser data removes the local list, leaving server records intact.
- [Itinerary](src/Itinerary.tsx) presents the schedule, travel, accommodation
  and estimated prices. To change a draft, write feedback and optionally
  select sections to research again. Start a new plan to replace core trip
  details through the form. Only an eligible draft shows **Approve plan**.
- [sample.json](src/sample.json) contains a fictional report from the
  [server demo](../server/scripts/demo.py). The sample preview sends no requests.

## Tests

Install dependencies in both directories first. From `client/` run the
following commands. The Playwright install is only needed once per browser version.

```sh
npm test
npm run build
npx playwright install chromium
npm run test:e2e
```

If Chrome is already installed on macOS, use it instead of downloading Chromium.

```sh
PLAYWRIGHT_CHROMIUM_EXECUTABLE='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' npm run test:e2e
```

Playwright starts Vite on port 4178 and a [test API](../server/scripts/browser_demo.py)
on port 8417 using the uv environment at `server/.venv`. The test API uses
a temporary SQLite database and simulated provider responses for the fixed
Goa example. It never sends research requests outside the machine.
Screenshots are saved under [docs/evidence](docs/evidence/).

## Design

The [MotionSites Wandor reference](https://motionsites.ai/?prompt=ai-trip-planner)
informed the centered layout. [The illustrated panorama](public/assets/world.svg)
and fonts load locally. [React Bits FadeContent](https://reactbits.dev/animations/fade-content)
by David Haz handles the reveal. The [local version](src/FadeContent.tsx)
respects reduced motion and keeps content visible if animation is skipped.
See [the component license](public/react-bits-license.txt).
