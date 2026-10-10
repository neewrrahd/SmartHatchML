
"""
SmartHatch SHT45 Dashboard Integration

Updates the Flask dashboard to read SHT45
environmental status instead of the old
ESP32 environment data.

Usage:
    python scripts/integrate_sht45_dashboard.py --check
    python scripts/integrate_sht45_dashboard.py --apply

Checks both files before editing.
Creates backups when applying changes.
Does not modify the database.
"""

import argparse
import shutil

from datetime import datetime
from pathlib import Path
from jinja2 import Environment


ROOT = Path(__file__).resolve().parents[1]

APP_PATH = ROOT / "dashboard" / "app.py"

HTML_PATH = (
    ROOT / "dashboard"
    / "templates"
    / "index.html"
)

SENSOR_PATH = (
    ROOT / "sensors"
    / "environment_status.py"
)

BACKUP_ROOT = (
    ROOT / "metadata" / "backups"
)


APP_IMPORT = """from egg_history.history import (
    get_egg_history,
    get_available_sessions
)
"""

NEW_IMPORT = """from sensors.environment_status import (
    get_environment_status
)
"""

APP_START = """# =========================================================
# ENVIRONMENT DATA
# =========================================================
"""

APP_END = """# =========================================================
# MAIN DASHBOARD
# =========================================================
"""

NEW_ENVIRONMENT = """# =========================================================
# ENVIRONMENT DATA - SHT45
# =========================================================

def get_environment():
    # Uses the same database as the Flask dashboard.
    # XH-W3001 heater control remains independent.
    return get_environment_status(
        db_path=DB_PATH
    )


"""

HTML_START = """    <!-- =========================================
         LAST ENVIRONMENT UPDATE
    ========================================= -->"""

HTML_END = """    <!-- =========================================
         EGG CARD MACRO
    ========================================= -->"""

NEW_HTML = """    <!-- =========================================
         SHT45 ENVIRONMENT STATUS
    ========================================= -->

    <div class="last-update">

        <p>
            <strong>Sensor:</strong>
            {{ environment.sensor_source }}
        </p>

        <p>
            <strong>Sensor Status:</strong>
            {{ environment.sensor_status }}
        </p>

        <p>
            <strong>Data Source:</strong>
            {{ environment.data_label }}
        </p>

        <p>
            <strong>Heater Controller:</strong>
            XH-W3001 (Independent)
        </p>

        <p>
            <strong>Last Environment Update:</strong>

            {% if environment.last_updated %}
                {{ environment.last_updated }}
            {% else %}
                No readings received
            {% endif %}
        </p>

    </div>



"""


def replace_section(text, start, end, replacement):
    if text.count(start) != 1:
        raise RuntimeError(
            "Start marker missing or duplicated."
        )

    if text.count(end) != 1:
        raise RuntimeError(
            "End marker missing or duplicated."
        )

    first = text.index(start)
    last = text.index(end)

    if first >= last:
        raise RuntimeError(
            "Section markers are out of order."
        )

    return (
        text[:first]
        + replacement
        + text[last:]
    )


def prepare_changes():

    if not SENSOR_PATH.is_file():
        raise FileNotFoundError(
            "SHT45 status module was not found."
        )

    original_app = APP_PATH.read_text(
        encoding="utf-8"
    )

    original_html = HTML_PATH.read_text(
        encoding="utf-8"
    )

    if original_app.count(APP_IMPORT) != 1:
        raise RuntimeError(
            "Expected Flask import was not found."
        )

    if "from sensors.environment_status import" in original_app:
        raise RuntimeError(
            "SHT45 integration already exists."
        )

    new_app = original_app.replace(
        APP_IMPORT,
        APP_IMPORT + "\n" + NEW_IMPORT,
        1
    )

    new_app = replace_section(
        new_app,
        APP_START,
        APP_END,
        NEW_ENVIRONMENT
    )

    new_html = replace_section(
        original_html,
        HTML_START,
        HTML_END,
        NEW_HTML
    )

    # Validate Python and Jinja syntax before writing.

    compile(
        new_app,
        str(APP_PATH),
        "exec"
    )

    Environment().parse(new_html)

    return new_app, new_html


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
    print("=== SmartHatch SHT45 Dashboard Migration ===")
    print()

    new_app, new_html = prepare_changes()

    print("[OK] Flask source checked")
    print("[OK] SHT45 integration checked")
    print("[OK] HTML template checked")
    print("[OK] Python syntax valid")
    print("[OK] Jinja template syntax valid")

    if args.check:

        print()
        print("RESULT: CHECK PASSED")
        print("No files were modified.")
        return

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    backup_dir = (
        BACKUP_ROOT
        / f"sht45_dashboard_{timestamp}"
    )

    backup_dir.mkdir(
        parents=True,
        exist_ok=False
    )

    shutil.copy2(
        APP_PATH,
        backup_dir / "app.py"
    )

    shutil.copy2(
        HTML_PATH,
        backup_dir / "index.html"
    )

    try:

        APP_PATH.write_text(
            new_app,
            encoding="utf-8"
        )

        HTML_PATH.write_text(
            new_html,
            encoding="utf-8"
        )

    except Exception:

        shutil.copy2(
            backup_dir / "app.py",
            APP_PATH
        )

        shutil.copy2(
            backup_dir / "index.html",
            HTML_PATH
        )

        raise

    print()
    print("Backup saved:", backup_dir)
    print()
    print("RESULT: MIGRATION APPLIED")
    print("Flask dashboard updated.")
    print("Existing SQLite data untouched.")


if __name__ == "__main__":
    main()
