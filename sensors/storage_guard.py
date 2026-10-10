
"""
SmartHatch Storage Safeguard

Checks disk space and database size.

- Blocks future logging when free space is below 1 GiB
- Warns when SQLite database reaches 512 MiB
- Never deletes experimental records
- Does not modify the database
- Does not control the XH-W3001 heater

The monitoring service will be connected
to these safeguards in the next step.
"""

import argparse
import shutil
import tempfile

from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]

DB_PATH = (
    PROJECT_DIR
    / "metadata"
    / "smarthatch.db"
)

GIB = 1024 ** 3
MIB = 1024 ** 2

MIN_FREE_BYTES = 1 * GIB
DATABASE_WARNING_BYTES = 512 * MIB


def evaluate_storage(free_bytes, database_bytes):
    """
    Decide if another environmental record
    can safely be written.
    """

    if free_bytes < 0 or database_bytes < 0:
        raise ValueError(
            "Storage values cannot be negative."
        )

    warnings = []

    write_allowed = (
        free_bytes >= MIN_FREE_BYTES
    )

    if not write_allowed:
        warnings.append(
            "LOW DISK SPACE: less than 1 GiB available"
        )

    if database_bytes >= DATABASE_WARNING_BYTES:
        warnings.append(
            "DATABASE SIZE WARNING: at least 512 MiB"
        )

    if not write_allowed:
        status = "BLOCKED"

    elif warnings:
        status = "WARNING"

    else:
        status = "OK"

    return {
        "status": status,
        "write_allowed": write_allowed,
        "free_space_gb": round(
            free_bytes / GIB, 2
        ),
        "database_size_mb": round(
            database_bytes / MIB, 2
        ),
        "warnings": warnings
    }


def check_storage(db_path=DB_PATH):
    """
    Read-only check of filesystem storage
    and database file size.
    """

    path = Path(db_path)

    if not path.is_file():
        raise FileNotFoundError(
            f"Database file not found: {path}"
        )

    free_bytes = shutil.disk_usage(
        path.parent
    ).free

    database_bytes = (
        path.stat().st_size
    )

    result = evaluate_storage(
        free_bytes,
        database_bytes
    )

    result["database_path"] = str(path)

    return result


def ensure_storage_available(db_path=DB_PATH):
    """
    Raise an error when storage is critically low.
    This function will be called by the monitor
    before future database writes.
    """

    result = check_storage(db_path)

    if not result["write_allowed"]:
        raise RuntimeError(
            "Environmental logging blocked: low disk space"
        )

    return result


def run_self_test():

    print()
    print("=== SmartHatch Storage Guard Test ===")
    print()

    normal = evaluate_storage(
        45 * GIB,
        60 * 1024
    )

    low_space = evaluate_storage(
        512 * MIB,
        60 * 1024
    )

    big_database = evaluate_storage(
        45 * GIB,
        600 * MIB
    )

    with tempfile.TemporaryDirectory() as folder:

        temporary_db = (
            Path(folder)
            / "test.db"
        )

        temporary_db.write_bytes(
            b"temporary test file"
        )

        actual_check = check_storage(
            temporary_db
        )

        temporary_db.unlink()

        try:

            check_storage(
                temporary_db
            )

        except FileNotFoundError:
            missing_file_detected = True

        else:
            missing_file_detected = False

    checks = {
        "Normal storage permitted":
            normal["write_allowed"],

        "Low disk space blocked":
            not low_space["write_allowed"],

        "Large database warning":
            (
                big_database["write_allowed"]
                and big_database["status"] == "WARNING"
            ),

        "Filesystem check works":
            (
                actual_check["database_path"]
                == str(temporary_db)
            ),

        "Missing database detected":
            missing_file_detected
    }

    for name, passed in checks.items():

        print(
            f"{name}: "
            f"{'PASS' if passed else 'FAIL'}"
        )

    if not all(checks.values()):
        raise RuntimeError(
            "Storage guard self-test failed."
        )

    print()
    print("RESULT: PASS")
    print(
        "REAL SmartHatch database was NOT modified."
    )


def main():

    parser = argparse.ArgumentParser()

    group = parser.add_mutually_exclusive_group(
        required=True
    )

    group.add_argument(
        "--self-test",
        action="store_true"
    )

    group.add_argument(
        "--check",
        action="store_true"
    )

    args = parser.parse_args()

    if args.self_test:

        run_self_test()
        return

    report = check_storage()

    print()
    print("=== SmartHatch Storage Health ===")
    print()

    print("Status:", report["status"])

    print(
        "Free space (GiB):",
        report["free_space_gb"]
    )

    print(
        "Database size (MiB):",
        report["database_size_mb"]
    )

    print(
        "Logging permitted:",
        report["write_allowed"]
    )

    for warning in report["warnings"]:
        print("Warning:", warning)

    print()
    print("READ-ONLY CHECK COMPLETE")

    if not report["write_allowed"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
