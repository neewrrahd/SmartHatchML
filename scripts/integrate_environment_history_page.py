
"""
SmartHatch Environment History Page Integration

Adds:
- /environment-history Flask page
- Environment History navigation button

Safety:
- Verifies exact insertion locations
- Checks Python and Jinja syntax
- Backs up existing files before modification
- Preserves existing dashboard functionality
- Does not modify SQLite
"""

import argparse
import shutil

from datetime import datetime
from pathlib import Path
from jinja2 import Environment


ROOT = Path(__file__).resolve().parents[1]

APP_PATH = ROOT / "dashboard" / "app.py"

INDEX_PATH = (
    ROOT / "dashboard"
    / "templates"
    / "index.html"
)

HISTORY_PATH = (
    ROOT / "dashboard"
    / "templates"
    / "environment_history.html"
)

BACKUP_ROOT = ROOT / "metadata" / "backups"


APP_ANCHOR = """# =========================================================
# HEALTH CHECK
# =========================================================

@app.route("/health")"""


NEW_ROUTE = """# =========================================================
# ENVIRONMENT HISTORY PAGE
# =========================================================

@app.route("/environment-history", methods=["GET"])
def environment_history_web():

    return render_template(
        "environment_history.html"
    )


"""


BUTTON_ANCHOR = """        <a
            href="/candling"
            class="action-button"
        >
            Candling Control
        </a>"""


NEW_BUTTON = """

        <a
            href="{{ url_for('environment_history_web') }}"
            class="action-button"
        >
            Environment History
        </a>"""


def replace_exact(source, old, new, description):

    count = source.count(old)

    if count != 1:
        raise RuntimeError(
            f"{description}: expected one matching "
            f"section, found {count}."
        )

    return source.replace(old, new, 1)


def prepare_changes():

    for path in (
        APP_PATH,
        INDEX_PATH,
        HISTORY_PATH
    ):
        if not path.is_file():
            raise FileNotFoundError(path)

    app_source = APP_PATH.read_text(
        encoding="utf-8"
    )

    index_source = INDEX_PATH.read_text(
        encoding="utf-8"
    )

    history_source = HISTORY_PATH.read_text(
        encoding="utf-8"
    )

    if '"/api/environment/history"' not in app_source:
        raise RuntimeError(
            "Environment History API was not found."
        )

    if '"/environment-history"' in app_source:
        raise RuntimeError(
            "Environment History page route already exists."
        )

    if "environment_history_web" in index_source:
        raise RuntimeError(
            "History navigation button already exists."
        )

    updated_app = replace_exact(
        app_source,
        APP_ANCHOR,
        NEW_ROUTE + APP_ANCHOR,
        "Flask page route"
    )

    updated_index = replace_exact(
        index_source,
        BUTTON_ANCHOR,
        BUTTON_ANCHOR + NEW_BUTTON,
        "Dashboard navigation button"
    )

    compile(
        updated_app,
        str(APP_PATH),
        "exec"
    )

    jinja = Environment()

    jinja.parse(updated_index)
    jinja.parse(history_source)

    return updated_app, updated_index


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
    print("=== SmartHatch History Page Integration ===")
    print()

    updated_app, updated_index = prepare_changes()

    print("[OK] Existing Flask dashboard found")
    print("[OK] History API detected")
    print("[OK] History page template found")
    print("[OK] Navigation button prepared")
    print("[OK] Flask page route prepared")
    print("[OK] Python syntax valid")
    print("[OK] Jinja templates valid")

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
        / f"history_page_{timestamp}"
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
        INDEX_PATH,
        backup_dir / "index.html"
    )

    try:

        APP_PATH.write_text(
            updated_app,
            encoding="utf-8"
        )

        INDEX_PATH.write_text(
            updated_index,
            encoding="utf-8"
        )

    except Exception:

        shutil.copy2(
            backup_dir / "app.py",
            APP_PATH
        )

        shutil.copy2(
            backup_dir / "index.html",
            INDEX_PATH
        )

        raise

    print()
    print("Backup saved:", backup_dir)
    print()
    print("RESULT: INTEGRATION APPLIED")
    print("Environment History page added.")
    print("Existing SQLite data was NOT modified.")


if __name__ == "__main__":
    main()
