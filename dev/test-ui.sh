#!/usr/bin/env bash
set -euo pipefail

project="aftersweep-ui-$$-$RANDOM-$RANDOM"
compose=(docker compose -p "$project" -f docker-compose.yml -f docker-compose.ui.yml)

cleanup() {
    local status=$?
    if (( status != 0 )); then
        "${compose[@]}" logs --no-color >&2 || true
    fi
    if ! "${compose[@]}" down --volumes --remove-orphans --rmi local; then
        printf 'Cleanup failed for test project %s. Retry teardown manually.\n' "$project" >&2
        if (( status == 0 )); then status=1; fi
    fi
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

browser=("${compose[@]}" run --rm --no-deps -T)
if [[ -n "${UI_SCREENSHOTS:-}" ]]; then
    # A bare directory name would create a persistent Docker volume.
    [[ "$UI_SCREENSHOTS" = /* ]] || UI_SCREENSHOTS="$PWD/$UI_SCREENSHOTS"
    browser+=(-e UI_SCREENSHOTS=/screenshots -v "$UI_SCREENSHOTS:/screenshots")
fi

"${compose[@]}" build browser
"${compose[@]}" up --build --wait --wait-timeout 90 frontend backend mcp db
"${browser[@]}" browser empty
"${compose[@]}" exec -T backend python manage.py seed_sweep
"${browser[@]}" browser seeded
