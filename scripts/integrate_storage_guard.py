
"""
SmartHatch Storage Guard Integration

Safely updates sensors/monitor_service.py.

Features:
- Checks exact source-code anchors
- Validates updated Python before writing
- Creates a backup before modification
- Prevents logging below 1 GiB free space
- Allows logging to resume after storage recovers

Does not modify the SQLite database.
"""

import argparse
import shutil

from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

TARGET = ROOT / "sensors" / "monitor_service.py"

GUARD_FILE = ROOT / "sensors" / "storage_guard.py"

BACKUP_ROOT = ROOT / "metadata" / "backups"


IMPORT_ANCHOR = """from sensors.environment_status import (
    get_environment_status
)
"""

IMPORT_REPLACEMENT = IMPORT_ANCHOR + """
from sensors.storage_guard import (
    check_storage
)
"""


SAVE_ANCHOR = """    saved = save_environment_reading(
        reading,
        db_path=db_path
    )
"""

SAVE_REPLACEMENT = """    # Prevent SQLite writes when storage is critically low.
    storage = check_storage(db_path)

    if not storage["write_allowed"]:
        return {
            "action": "blocked",
            "mode": mode,
            "status": status,
            "reason": "Low disk space",
            "free_space_gb": storage["free_space_gb"]
        }

""" + SAVE_ANCHOR


LOOP_START = """    cycles = 0

    try:
"""

LOOP_REPLACEMENT = """    cycles = 0
    storage_blocked = False

    try:
"""


DISPLAY_ANCHOR = """            if result["action"] == "saved":

                print(
"""

DISPLAY_REPLACEMENT = """            if result["action"] == "blocked":

                if not storage_blocked:
                    print(
                        "[STORAGE WARNING] Environmental logging "
                        "paused: less than 1 GiB available.",
                        flush=True
                    )

                storage_blocked = True

            elif result["action"] == "saved":

                if storage_blocked:
                    print(
                        "[STORAGE OK] Environmental logging resumed.",
                        flush=True
                    )

                    storage_blocked = False

                print(
"""


def replace_exact(text, old, new, name):

    occurrences = text.count(old)

    if occurrences != 1:
        raise RuntimeError(
            f"{name}: expected one matching section, "
            f"found {occurrences}."
        )

    return text.replace(old, new, 1)


def prepare_update():

    if not TARGET.is_file():
        raise FileNotFoundError(TARGET)

    if not GUARD_FILE.is_file():
        raise FileNotFoundError(GUARD_FILE)

    original = TARGET.read_text(
        encoding="utf-8"
    )

    if "from sensors.storage_guard import" in original:
        raise RuntimeError(
            "Storage guard integration already exists."
        )

    updated = replace_exact(
        original,
        IMPORT_ANCHOR,
        IMPORT_REPLACEMENT,
        "Storage guard import"
    )

    updated = replace_exact(
        updated,
        SAVE_ANCHOR,
        SAVE_REPLACEMENT,
        "Pre-write storage check"
    )

    updated = replace_exact(
        updated,
        LOOP_START,
        LOOP_REPLACEMENT,
        "Monitoring loop initialization"
    )

    updated = replace_exact(
        updated,
        DISPLAY_ANCHOR,
        DISPLAY_REPLACEMENT,
        "Monitoring loop storage warning"
    )

    compile(
        updated,
        str(TARGET),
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
    print("=== SmartHatch Storage Guard Integration ===")
    print()

    updated = prepare_update()

    print("[OK] Monitoring service found")
    print("[OK] Storage safeguard found")
    print("[OK] Pre-write protection prepared")
    print("[OK] Storage recovery handling prepared")
    print("[OK] Updated Python syntax valid")

    if args.check:
        print()
        print("RESULT: CHECK PASSED")
        print("No files were modified.")
        return

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S"
    )

    BACKUP_ROOT.mkdir(
        parents=True,
        exist_ok=True
    )

    backup = BACKUP_ROOT / (
        f"monitor_service_before_storage_{timestamp}.py"
    )

    if backup.exists():
        raise FileExistsError(backup)

    shutil.copy2(TARGET, backup)

    try:
        TARGET.write_text(
            updated,
            encoding="utf-8"
        )
    except Exception:
        shutil.copy2(backup, TARGET)
        raise

    print()
    print("Backup saved:", backup)
    print("RESULT: INTEGRATION APPLIED")
    print("Real SmartHatch database was NOT modified.")


if __name__ == "__main__":
    main()
