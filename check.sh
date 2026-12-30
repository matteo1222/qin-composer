#!/bin/sh
# Everything that must hold before a change goes in. About a minute.
set -e
cd "$(dirname "$0")"
ruff format --check .
ruff check .
qin fmt --check examples/*.qin
qin check --strict --quiet examples/*.qin
pytest "$@"
