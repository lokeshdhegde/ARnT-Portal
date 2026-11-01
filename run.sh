#!/usr/bin/env bash
# Foreground entry point; shares the production launcher and its cached build.
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ "${1:-}" == "--no-open" ]]; then
    bash "$ROOT_DIR/ARTPortal.command" --no-open start
else
    bash "$ROOT_DIR/ARTPortal.command" start
fi
cleanup() { bash "$ROOT_DIR/ARTPortal.command" stop; }
trap cleanup EXIT
trap 'exit 130' INT TERM HUP
echo "Press Ctrl+C to stop ARTPortal. Logs: .run/launcher/"
while true; do
    for service in api web; do
        pidfile="$ROOT_DIR/.run/launcher/$service.pid"
        [[ -f "$pidfile" ]] && kill -0 "$(cat "$pidfile")" 2>/dev/null || exit 0
    done
    sleep 2
done
