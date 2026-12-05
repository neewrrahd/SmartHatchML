from pathlib import Path
import sqlite3
import sys

from app import create_app
from database.database import db


EXPECTED_COLUMNS = [
    "id",
    "egg_id",
    "captured_at",
    "classification",
    "confidence",
    "review_required",
    "image_path",
    "model_version"
]


CREATE_TABLE_SQL = """
CREATE TABLE candling_results_new (
    id INTEGER NOT NULL,
    egg_id INTEGER NOT NULL,
    captured_at DATETIME NOT NULL,
    classification VARCHAR(50),
    confidence FLOAT,
    review_required BOOLEAN NOT NULL,
    image_path VARCHAR(255),
    model_version VARCHAR(50),

    PRIMARY KEY (id),

    CONSTRAINT check_candling_classification
    CHECK (
        classification IS NULL
        OR classification IN ('fertile', 'infertile')
    ),

    CONSTRAINT check_candling_confidence
    CHECK (
        confidence IS NULL
        OR confidence BETWEEN 0 AND 1
    ),

    FOREIGN KEY (egg_id)
    REFERENCES eggs (id)
)
"""


def get_database_path(app):
    database_path = Path(db.engine.url.database)

    if not database_path.is_absolute():
        database_path = Path(app.instance_path) / database_path

    return database_path


def verify_backup(app):

    backup_dir = Path(app.instance_path) / "backups"

    backups = sorted(
        backup_dir.glob("smarthatchml_pre_candling_*.db")
    )

    if not backups:
        raise RuntimeError(
            "No verified pre-candling database backup found."
        )

    backup_path = backups[-1]

    with sqlite3.connect(str(backup_path)) as connection:
        result = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

    if result != "ok":
        raise RuntimeError(
            f"Backup integrity failed: {result}"
        )

    print("[PASS] Existing database backup verified.")
    print("Backup:", backup_path)


def migrate():

    app = create_app()

    with app.app_context():

        database_path = get_database_path(app)

        if not database_path.exists():
            raise FileNotFoundError(database_path)

        verify_backup(app)

        print("\n========== CANDLING DATABASE MIGRATION ==========")
        print("Database:", database_path)

        connection = sqlite3.connect(str(database_path))
        connection.row_factory = sqlite3.Row

        try:

            # Must be disabled before starting the transaction.
            connection.execute("PRAGMA foreign_keys = OFF")

            connection.execute("BEGIN IMMEDIATE")

            table = connection.execute(
                """
                SELECT sql
                FROM sqlite_master
                WHERE type = 'table'
                AND name = 'candling_results'
                """
            ).fetchone()

            if table is None:
                raise RuntimeError(
                    "candling_results table does not exist."
                )

            current_schema = table["sql"].lower()

            if (
                "'fertile'" in current_schema
                and "'infertile'" in current_schema
                and "visible_embryonic_development" not in current_schema
            ):
                print("[INFO] Classification constraint is already updated.")
                connection.rollback()
                return

            columns = [
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(candling_results)"
                ).fetchall()
            ]

            if columns != EXPECTED_COLUMNS:
                raise RuntimeError(
                    f"Unexpected table columns: {columns}"
                )

            # Never silently convert old biological labels.
            unsupported = connection.execute(
                """
                SELECT id, classification
                FROM candling_results
                WHERE classification IS NOT NULL
                AND LOWER(classification)
                    NOT IN ('fertile', 'infertile')
                """
            ).fetchall()

            if unsupported:
                raise RuntimeError(
                    "Existing records contain classifications "
                    "that require manual review before migration: "
                    f"{[dict(row) for row in unsupported]}"
                )

            temporary_table = connection.execute(
                """
                SELECT name
                FROM sqlite_master
                WHERE type = 'table'
                AND name = 'candling_results_new'
                """
            ).fetchone()

            if temporary_table:
                raise RuntimeError(
                    "Temporary migration table already exists. "
                    "Inspect the database before proceeding."
                )

            # Preserve explicit indexes and triggers.
            preserved_objects = connection.execute(
                """
                SELECT type, name, sql
                FROM sqlite_master
                WHERE tbl_name = 'candling_results'
                AND type IN ('index', 'trigger')
                AND sql IS NOT NULL
                """
            ).fetchall()

            original_count = connection.execute(
                "SELECT COUNT(*) FROM candling_results"
            ).fetchone()[0]

            print("Existing candling records:", original_count)

            # Create replacement table.
            connection.execute(CREATE_TABLE_SQL)

            # Copy all existing records.
            columns_sql = ", ".join(EXPECTED_COLUMNS)

            connection.execute(
                f"""
                INSERT INTO candling_results_new ({columns_sql})
                SELECT {columns_sql}
                FROM candling_results
                """
            )

            copied_count = connection.execute(
                "SELECT COUNT(*) FROM candling_results_new"
            ).fetchone()[0]

            if copied_count != original_count:
                raise RuntimeError(
                    "Record count mismatch during migration."
                )

            connection.execute(
                "DROP TABLE candling_results"
            )

            connection.execute(
                """
                ALTER TABLE candling_results_new
                RENAME TO candling_results
                """
            )

            # Restore indexes and triggers.
            for item in preserved_objects:
                connection.execute(item["sql"])

            # Verify foreign keys before committing.
            violations = connection.execute(
                "PRAGMA foreign_key_check(candling_results)"
            ).fetchall()

            if violations:
                raise RuntimeError(
                    f"Foreign-key violations: {violations}"
                )

            connection.commit()

            # Re-enable foreign keys.
            connection.execute("PRAGMA foreign_keys = ON")

            print("\n========== MIGRATION RESULTS ==========")
            print("Original records:", original_count)
            print("Copied records:", copied_count)
            print("Classification constraint: UPDATED")
            print("Foreign keys: ENABLED")
            print("[PASS] Candling migration completed.")

            schema = connection.execute(
                """
                SELECT sql
                FROM sqlite_master
                WHERE type = 'table'
                AND name = 'candling_results'
                """
            ).fetchone()

            print("\nUpdated table schema:")
            print(schema["sql"])

        except Exception:

            connection.rollback()

            print("\n[ERROR] Migration failed.")
            print("Transaction rolled back.")

            raise

        finally:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.close()


if __name__ == "__main__":

    try:
        migrate()

    except Exception as error:
        print(
            f"\nMigration stopped: {type(error).__name__}: {error}"
        )
        sys.exit(1)
