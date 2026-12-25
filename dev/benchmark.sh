#!/usr/bin/env bash
# Run one scale in a fresh private network. Keep build logs off measurement stdout.
set -euo pipefail

scale=${1-10000}
if (( $# > 1 )) || [[ ! $scale =~ ^(10000|100000|1000000)$ ]]; then
    echo 'Usage: [UI=1] bash dev/benchmark.sh [10000|100000|1000000]' >&2
    exit 2
fi

project="asbench_$$_${RANDOM}_${RANDOM}"
override=$(mktemp "${TMPDIR:-/tmp}/asbench.XXXXXXXX")
compose=(docker compose -p "$project" -f docker-compose.yml -f docker-compose.ui.yml -f "$override")
cleanup() {
    local status=$?
    if ! "${compose[@]}" down --volumes --rmi local >&2; then
        echo "Check cleanup of benchmark project $project." >&2
        if (( status == 0 )); then status=1; fi
    fi
    rm -f "$override" || true
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# The fixture loader also checks the actual database name before making changes.
cat > "$override" <<YAML
services:
  db:
    environment:
      POSTGRES_DB: $project
    healthcheck:
      test: ["CMD", "pg_isready", "-h", "127.0.0.1", "-U", "aftersweep", "-d", "$project"]
  backend:
    environment:
      POSTGRES_DB: $project
YAML

echo "Benchmark project $project at $scale jobs" >&2
"${compose[@]}" up --build --wait --wait-timeout 90 db backend mcp frontend >&2
execute=("${compose[@]}" exec -T -e "SCALE=$scale")
"${execute[@]}" backend sh -c 'cat > /tmp/query_variants.py' < dev/query_variants.py
"${execute[@]}" -e PYTHONPATH=/tmp backend python manage.py shell --no-imports < dev/measure.py
"${execute[@]}" mcp python - < dev/payload_check.py | sed '/^MCP initialized, /d'
if [[ ${UI:-0} == 1 ]]; then
    "${compose[@]}" build browser >&2
    "${compose[@]}" run --rm --no-deps -T --entrypoint python \
        -e "SCALE=$scale" browser -u scale.py
fi
