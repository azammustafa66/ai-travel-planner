# AI Travel Planner

Plan a trip with a starting city and a group budget, or describe it in your
own words. Choose a destination, review the research, request changes and
approve an itinerary. The app doesn't book tickets or rooms.

- [client](client/README.md) contains the React, TypeScript and Vite interface.
- [server](server/README.md) contains FastAPI, LangGraph, SQLite and optional LangSmith tracing.
- [Architecture](ARCHITECTURE.md) explains the system, agent workflow and deployment boundaries.
- [Follow a request through the agents](server/docs/backend.md) or [preview the planner](client/docs/evidence/1440x900.png).

## Run with Docker

The client and server have independent Dockerfiles, so they can be built and
deployed on separate hosts. Build both images from the project root.

```sh
docker build -t wandor-server:local server
docker build -t wandor-client:local client
```

For local use, create a Docker network and start the server. Copy
`server/.env.example` to `server/.env` and fill in your provider keys for live
research. Leave out `--env-file server/.env` to try the sample without keys.

```sh
docker network create wandor
docker run -d --name wandor-server --network wandor \
  -p 127.0.0.1:8000:8000 --env-file server/.env \
  -v wandor-data:/app/data wandor-server:local
```

Start the client independently.

```sh
docker run -d --name wandor-client --network wandor \
  -p 127.0.0.1:8080:8080 \
  -e PLANNER_SERVER=http://wandor-server:8000 wandor-client:local
```

Open [Wandor](http://127.0.0.1:8080) or [FastAPI docs](http://127.0.0.1:8000/docs).
The `wandor-data` named volume retains SQLite trips when the server is replaced.
Stop and start either container independently with `docker stop` and
`docker start`.

For separate deployments, use `server/` and `client/` as their respective
build contexts. Set the client's `PLANNER_SERVER` environment variable to the
deployed backend origin, for example `https://api.example.com` without a
trailing slash. Nginx forwards browser requests from `/api` to that origin.
Configure provider keys on the server only and mount persistent storage at
`/app/data`. Both images support a runtime `PORT` variable (8000 for the
server, 8080 for the client by default). The API has no user authentication,
so restrict access when deploying it.

Run `sh scripts/docker-smoke.sh` to build both images, verify the proxy,
and test SQLite persistence using temporary containers and a temporary
volume.

## Try the interface without API keys

Use Node.js 24 and npm. From the project root run the following commands.

```sh
cd client
npm ci
npm run dev
```

Open the local URL printed by Vite and select **Preview sample trip**.
This example shows a fictional two-day trip to Goa. It works without FastAPI.

## Plan a live trip

Keep Vite running. In a second terminal, start from the project root and
install the Python dependencies with uv.

```sh
cd server
uv sync --locked
cp -n .env.example .env
```

Fill in `GEMINI_API_KEY` and `FIRECRAWL_API_KEY` in `server/.env`.
Live requests can use paid provider credits. Keep keys on the server.
Run this command in the same terminal.

```sh
uv run --locked uvicorn app.main:create_app --factory --reload
```

In the client, enter your details and select **Plan my trip**.
Leave the destination blank for suggestions. The agents may need a few
minutes. Check **My trips** to reopen a plan in this browser.

Keep both processes on localhost. The API has no user authentication.
Stop each process with Ctrl+C. See [the client guide](client/README.md)
to run the full browser walkthrough with fictional research.
