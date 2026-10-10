
"""
SmartHatch Environmental History API Integration

Adds a read-only environmental history endpoint
to the existing Flask dashboard.

Endpoint:
    GET /api/environment/history?period=24h

Safety:
- Checks exact source-code anchors
- Validates Python syntax before modifying files
- Creates a backup before applying changes
- Does not modify the database
- Preserves existing Flask routes
"""

import argparse
import shutil

from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

APP_PATH = ROOT / "dashboard" / "app.py"

HISTORY_PATH = (
    ROOT / "sensors" / "environment_history.py"
)

BACKUP_DIR = ROOT / "metadata" / "backups"


IMPORT_ANCHOR = """from sensors.environment_status import (
    get_environment_status
)
"""

NEW_IMPORT = """from sensors.environment_history import (
    get_environment_history,
    PERIODS
)
"""

HEALTH_ANCHOR = """# =========================================================
# HEALTH CHECK
# =========================================================

@app.route("/health")"""


NEW_API = """# =========================================================
# SHT45 ENVIRONMENT HISTORY API
# =========================================================

@app.route(
    "/api/environment/history",
    methods=["GET"]
)
def environment_history_api():

    period = request.args.get(
        "period",
        "24h"
    )

    if period not in PERIODS:

        return {
            "error": "Invalid history period",
            "allowed_periods": list(PERIODS.keys())
        }, 400

    # Reads environmental history from SQLite.
    # Does not modify records or control hardware.

    return get_environment_history(
        period=period,
        db_path=DB_PATH
    )


"""


def replace_exact(text, old, new, name):

    count = text.count(old)

    if count != 1:
        raise RuntimeError(
            f"{name}: expected one matching section, "
            f"found {count}."
        )

    return text.replace(old, new, 1)


def prepare_update():

    if not APP_PATH.is_file():
        raise FileNotFoundError(APP_PATH)

    if not HISTORY_PATH.is_file():
        raise FileNotFoundError(HISTORY_PATH)

    original = APP_PATH.read_text(
        encoding="utf-8"
    )

    if '"/api/environment/history"' in original:
        raise RuntimeError(
            "Environmental history API already exists."
        )

    updated = replace_exact(
        original,
        IMPORT_ANCHOR,
        IMPORT_ANCHOR + "\n" + NEW_IMPORT,
        "History module import"
    )

    updated = replace_exact(
        updated,
        HEALTH_ANCHOR,
        NEW_API + HEALTH_ANCHOR,
        "Flask API insertion"
    )

    compile(
        updated,
        str(APP_PATH),
        "exec"
    )

    return updated


def main():

    parser = argparse.ArgumentParser()

    actions = parser.add_mutually_exclusive_group(
        required=True
    )

    actions.add_argument(
        "--check",
        action="store_true"
    )

    actions.add_argument(
        "--apply",
        action="store_true"
    )

    args = parser.parse_args()

    print()
    print("=== SmartHatch History API Integration ===")
    print()

    updated = prepare_update()

    print("[OK] Existing Flask dashboard found")
    print("[OK] Environmental history module found")
    print("[OK] New API route prepared")
    print("[OK] Existing routes preserved")
    print("[OK] Updated Python syntax valid")

    if args.check:

        print()
        print("RESULT: CHECK PASSED")
        print("No files were modified.")
        return

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    BACKUP_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    backup = BACKUP_DIR / (
        f"app_before_history_api_{timestamp}.py"
    )

    if backup.exists():
        raise FileExistsError(backup)

    shutil.copy2(APP_PATH, backup)

    try:

        APP_PATH.write_text(
            updated,
            encoding="utf-8"
        )

    except Exception:

        shutil.copy2(
            backup,
            APP_PATH
        )

        raise

    print()
    print("Backup saved:", backup)
    print()
    print("RESULT: INTEGRATION APPLIED")
    print("Environmental history API added.")
    print("Existing SQLite data was NOT modified.")


if __name__ == "__main__":
    main()
