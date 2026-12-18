#!/usr/bin/env bash
# One command: start a throwaway local SeismoScope, run evaluate.py against it, stop everything.
# Needs uv, postgres and redis-server in PATH. Docker, infra/.env and the production server are not used.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
backend="$here/../backend"
work="$here/.work"
api_port="${API_PORT:-58000}" pg_port="${PG_PORT:-55432}" redis_port="${REDIS_PORT:-56379}"
run="$work/run"
caller="$PWD"

for tool in uv initdb pg_ctl createdb redis-server; do
  command -v "$tool" >/dev/null || { echo "$tool not found in PATH" >&2; exit 1; }
done
for port in "$api_port" "$pg_port" "$redis_port"; do
  if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then echo "port $port is busy" >&2; exit 1; fi
done

mkdir -p "$work"
[ -x "$work/venv/bin/python" ] || uv venv --quiet --python 3.12 "$work/venv"
VIRTUAL_ENV="$work/venv" uv pip install --quiet -r "$here/requirements.txt"
export PATH="$work/venv/bin:$PATH"

pids=()
cleanup() {
  for pid in ${pids[@]+"${pids[@]}"}; do kill "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
  pg_ctl -D "$run/pg" -m fast stop >/dev/null 2>&1 || true
}
trap cleanup EXIT
trap 'exit 130' INT TERM

# A fresh database and an empty cache on every run.
rm -rf "$run"
mkdir -p "$run/waveforms"
export LC_ALL="${LC_ALL:-en_US.UTF-8}"
initdb -D "$run/pg" -U seismoscope -A trust >"$run/initdb.log"
pg_ctl -D "$run/pg" -l "$run/postgres.log" -o "-p $pg_port -h 127.0.0.1 -c unix_socket_directories=''" -w start >/dev/null
createdb -h 127.0.0.1 -p "$pg_port" -U seismoscope seismoscope
redis-server --bind 127.0.0.1 --port "$redis_port" --save "" --appendonly no --dir "$run" >"$run/redis.log" 2>&1 &
pids+=($!)

export PYTHONPATH="$backend/src" PYTHONDONTWRITEBYTECODE=1
export DATABASE_URL="postgresql+asyncpg://seismoscope@127.0.0.1:$pg_port/seismoscope"
export REDIS_URL="redis://127.0.0.1:$redis_port/0" WAVEFORM_STORAGE_PATH="$run/waveforms"
export WORKER_POLL_SECONDS="${WORKER_POLL_SECONDS:-1}"  # as in the thesis run; the default of the system is 3
(cd "$backend" && alembic upgrade head) >"$run/alembic.log" 2>&1 || { cat "$run/alembic.log" >&2; exit 1; }
cd "$run"
uvicorn seismoscope.main:app --host 127.0.0.1 --port "$api_port" >"$run/api.log" 2>&1 &
pids+=($!)
python -m seismoscope.worker >"$run/worker.log" 2>&1 &
pids+=($!)
api="http://127.0.0.1:$api_port/api/v1"
curl --silent --fail --output /dev/null --retry 60 --retry-delay 1 --retry-all-errors "$api/health/ready" \
  || { echo "API did not start, see $run/api.log" >&2; exit 1; }

cd "$caller"  # a relative --output belongs to the caller
python "$here/evaluate.py" --api "$api" "$@"
