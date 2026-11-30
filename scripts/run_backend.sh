#!/usr/bin/env bash
set -e
cd "$(dirname "$0")/.."
python3 scripts/bootstrap.py
exec .venv/bin/python backend/run.py
