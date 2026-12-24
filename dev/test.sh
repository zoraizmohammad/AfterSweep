#!/usr/bin/env bash
set -euo pipefail

project="aftersweep-test-$$-$RANDOM-$RANDOM"
compose=(docker compose -p "$project" -f docker-compose.yml)

cleanup() {
    local status=$?
    if (( status != 0 )); then
        "${compose[@]}" logs --no-color >&2 || true
    fi
    if ! "${compose[@]}" down --volumes --remove-orphans --rmi local; then
        printf 'Warning: cleanup failed for test project %s. Retry teardown manually.\n' "$project" >&2
    fi
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

"${compose[@]}" up --build --wait --wait-timeout 90
"${compose[@]}" exec -T backend python manage.py makemigrations --check --dry-run
"${compose[@]}" exec -T backend python manage.py test --noinput
"${compose[@]}" run --rm --no-deps -T mcp python client.py
