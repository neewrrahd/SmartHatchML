#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(git rev-parse --show-toplevel)"
cd "$PROJECT_ROOT"

EXPECTED_BRANCH="feature/esp32-usb-controller"
CURRENT_BRANCH="$(git branch --show-current)"

if [[ "$CURRENT_BRANCH" != "$EXPECTED_BRANCH" ]]; then
    echo "ERROR: Expected branch $EXPECTED_BRANCH, found $CURRENT_BRANCH."
    exit 1
fi

if [[ -n "$(git status --porcelain)" ]]; then
    echo "ERROR: Working tree is not clean. Commit or preserve local changes before deployment."
    git status -sb
    exit 1
fi

echo
echo "========== SMART HATCH HEATER TELEMETRY DEPLOYMENT =========="
echo "Repository: $PROJECT_ROOT"
echo "Branch: $CURRENT_BRANCH"

echo
echo "========== UPDATE SOURCE =========="
git pull --ff-only

if [[ ! -x ".venv/bin/python" ]]; then
    echo "ERROR: .venv/bin/python was not found. Check the project virtual environment."
    exit 1
fi

source .venv/bin/activate

echo
echo "========== FULL BACKEND REGRESSION TESTS =========="
python -m pytest -q

echo
echo "========== SQLITE MIGRATION =========="
python scripts/migrate_heater_command.py

echo
echo "========== DATABASE SCHEMA VERIFICATION =========="
python - <<'PY'
from app import create_app
from database.database import db
from sqlalchemy import inspect

app = create_app()

with app.app_context():
    inspector = inspect(db.engine)
    columns = {
        column["name"]: column
        for column in inspector.get_columns("controller_telemetry")
    }

    if "heater_command" not in columns:
        raise SystemExit("FAIL: heater_command column is missing.")

    column = columns["heater_command"]
    print("Column:", column["name"])
    print("Type:", column["type"])
    print("Nullable:", column["nullable"])

    if not column["nullable"]:
        raise SystemExit("FAIL: heater_command should remain nullable for historical records.")

    print("PASS: database schema verified.")
PY

echo
echo "========== DEPLOYMENT PREPARATION COMPLETE =========="
echo "Backend tests passed and SQLite migration is verified."
echo "The Flask service has NOT been restarted by this script."
echo "Restart your existing SmartHatchML service using its normal project procedure when ready."