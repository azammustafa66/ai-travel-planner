#!/bin/sh
# Verify the two independent images together without credentials or host ports.
set -eu
cd "$(dirname "$0")/.."

name="wandor-smoke-$$"
network="$name"
volume="$name"
server="$name-server"
client="$name-client"

cleanup() {
    docker rm -f "$client" "$server" >/dev/null 2>&1 || true
    docker network rm "$network" >/dev/null 2>&1 || true
    docker volume rm "$volume" >/dev/null 2>&1 || true
}
trap cleanup EXIT

docker build -t wandor-server:local server
docker build -t wandor-client:local client
docker network create "$network" >/dev/null
docker volume create "$volume" >/dev/null

start_server() {
    docker run -d --name "$server" --network "$network" \
        --mount "type=volume,source=$volume,target=/app/data" \
        wandor-server:local >/dev/null
}

wait_healthy() {
    count=0
    until [ "$(docker inspect --format '{{.State.Health.Status}}' "$1")" = healthy ]; do
        count=$((count + 1))
        if [ "$count" -ge 60 ]; then
            docker logs "$1"
            return 1
        fi
        sleep 1
    done
}

start_server
wait_healthy "$server"
docker run -d --name "$client" --network "$network" \
    -e "PLANNER_SERVER=http://$server:8000" wandor-client:local >/dev/null
wait_healthy "$client"
docker exec "$client" wget -qO- http://127.0.0.1:8080/ | grep -q 'Wandor'
docker exec "$client" wget -qO- http://127.0.0.1:8080/api/health | grep -q '"status":"ok"'

# A POST has to reach FastAPI with its request body and return the correct status.
docker exec "$client" sh -c 'wget -S -O /dev/null --header "Content-Type: application/json" --post-data "{\"message\":\"Goa\"}" http://127.0.0.1:8080/api/trips 2>&1 || true' | grep -q '503'

# Verify SQLite access as the runtime user and persistence across recreation.
docker exec "$server" python -c 'import sqlite3; db = sqlite3.connect("/app/data/smoke.db"); db.execute("CREATE TABLE probe (value TEXT)"); db.execute("INSERT INTO probe VALUES (?)", ("ok",)); db.commit()'
docker rm -f "$server" >/dev/null
start_server
wait_healthy "$server"
docker exec "$server" python -c 'import sqlite3; db = sqlite3.connect("/app/data/smoke.db"); assert db.execute("SELECT value FROM probe").fetchone() == ("ok",)'
echo 'Docker smoke checks passed.'
