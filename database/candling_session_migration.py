"""Safely add the no_detections status to candling_sessions.

The existing table is rebuilt only when its SQLite CHECK constraint does not
already permit the new status. Existing rows, IDs, foreign keys, explicit
indexes, and triggers are preserved. Historical zero-detection sessions are
reclassified as no_detections, except sessions already marked failed.
"""

import re


TABLE_NAME = "candling_sessions"
TEMP_TABLE_NAME = "candling_sessions__migration_new"

ALLOWED_STATUSES = {
    "pending_assignment",
    "partially_assigned",
    "assigned",
    "failed",
    "no_detections",
}

EXPECTED_COLUMNS = {
    "id",
    "batch_id",
    "source_image_path",
    "annotated_image_path",
    "results_json_path",
    "detection_count",
    "status",
    "created_at",
}


def _quote_identifier(value):
    """Quote a SQLite identifier safely."""
    return '"' + str(value).replace('"', '""') + '"'


def _table_exists(cursor, table_name):
    row = cursor.execute(
        """
        SELECT 1
        FROM sqlite_master
        WHERE type = 'table' AND name = ?
        """,
        (table_name,)
    ).fetchone()

    return row is not None


def _foreign_key_clauses(cursor, table_name):
    rows = cursor.execute(
        f"PRAGMA foreign_key_list({_quote_identifier(table_name)})"
    ).fetchall()

    grouped = {}

    for row in rows:
        # PRAGMA foreign_key_list columns:
        # id, seq, table, from, to, on_update, on_delete, match
        grouped.setdefault(row[0], []).append(row)

    clauses = []

    for foreign_key_id in sorted(grouped):
        items = sorted(
            grouped[foreign_key_id],
            key=lambda item: item[1]
        )

        parent_table = items[0][2]
        local_columns = [
            _quote_identifier(item[3])
            for item in items
        ]
        remote_columns = [
            _quote_identifier(item[4])
            for item in items
        ]

        clause = (
            "FOREIGN KEY "
            f"({', '.join(local_columns)}) "
            f"REFERENCES {_quote_identifier(parent_table)} "
            f"({', '.join(remote_columns)})"
        )

        on_update = items[0][5]
        on_delete = items[0][6]

        if on_update and on_update.upper() != "NO ACTION":
            clause += f" ON UPDATE {on_update}"

        if on_delete and on_delete.upper() != "NO ACTION":
            clause += f" ON DELETE {on_delete}"

        clauses.append(clause)

    return clauses


def migrate_candling_session_status(engine):
    """Add no_detections while preserving existing SQLite candling records.

    Returns True if a migration or historical status correction was applied,
    otherwise False.
    """

    if engine.dialect.name != "sqlite":
        raise RuntimeError(
            "Candling session status migration currently requires SQLite."
        )

    raw_connection = engine.raw_connection()
    cursor = raw_connection.cursor()
    foreign_keys_before = None

    try:
        # Ensure no transaction is active before changing PRAGMA settings.
        raw_connection.rollback()

        table_row = cursor.execute(
            """
            SELECT sql
            FROM sqlite_master
            WHERE type = 'table' AND name = ?
            """,
            (TABLE_NAME,)
        ).fetchone()

        # A fresh database has no table yet. db.create_all() will create it
        # directly from the updated SQLAlchemy model.
        if table_row is None:
            return False

        original_ddl = table_row[0] or ""

        # If the constraint already includes no_detections, only correct
        # historical zero-detection sessions if any remain misclassified.
        if "no_detections" in original_ddl.lower():
            cursor.execute("BEGIN IMMEDIATE")
            cursor.execute(
                """
                UPDATE candling_sessions
                SET status = 'no_detections'
                WHERE detection_count = 0
                  AND status NOT IN ('failed', 'no_detections')
                """
            )
            changed = cursor.rowcount > 0
            raw_connection.commit()
            return changed

        table_info = cursor.execute(
            f"PRAGMA table_info({_quote_identifier(TABLE_NAME)})"
        ).fetchall()

        column_names = [row[1] for row in table_info]

        if set(column_names) != EXPECTED_COLUMNS:
            raise RuntimeError(
                "Unexpected candling_sessions schema. "
                "The migration was stopped without changing the database. "
                f"Expected columns: {sorted(EXPECTED_COLUMNS)}; "
                f"found: {sorted(column_names)}."
            )

        # Refuse to silently discard custom UNIQUE constraints.
        index_rows = cursor.execute(
            f"PRAGMA index_list({_quote_identifier(TABLE_NAME)})"
        ).fetchall()

        unique_constraints = [
            row for row in index_rows
            if bool(row[2]) and len(row) > 3 and row[3] == "u"
        ]

        if unique_constraints:
            raise RuntimeError(
                "Custom UNIQUE constraints exist on candling_sessions. "
                "The migration was stopped to avoid losing them."
            )

        # Preserve explicit indexes and triggers attached to this table.
        explicit_indexes = [
            row[0]
            for row in cursor.execute(
                """
                SELECT sql
                FROM sqlite_master
                WHERE type = 'index'
                  AND tbl_name = ?
                  AND sql IS NOT NULL
                """,
                (TABLE_NAME,)
            ).fetchall()
            if row[0]
        ]

        triggers = [
            row[0]
            for row in cursor.execute(
                """
                SELECT sql
                FROM sqlite_master
                WHERE type = 'trigger'
                  AND tbl_name = ?
                  AND sql IS NOT NULL
                """,
                (TABLE_NAME,)
            ).fetchall()
            if row[0]
        ]

        # The current model defines exactly two CHECK constraints. If a
        # custom schema has additional CHECK clauses, stop rather than
        # silently remove them during the rebuild.
        check_count = len(
            re.findall(r"\bCHECK\s*\(", original_ddl, flags=re.IGNORECASE)
        )

        if check_count > 2:
            raise RuntimeError(
                "Additional CHECK constraints exist on candling_sessions. "
                "The migration was stopped to preserve the custom schema."
            )

        statuses = {
            row[0]
            for row in cursor.execute(
                "SELECT DISTINCT status FROM candling_sessions"
            ).fetchall()
        }

        invalid_statuses = statuses - ALLOWED_STATUSES

        if invalid_statuses:
            raise RuntimeError(
                "Unexpected candling session statuses were found. "
                "The migration was stopped without changing the database: "
                f"{sorted(invalid_statuses)}."
            )

        if _table_exists(cursor, TEMP_TABLE_NAME):
            raise RuntimeError(
                f"Temporary migration table {TEMP_TABLE_NAME} already exists. "
                "Inspect the database before retrying."
            )

        foreign_key_clauses = _foreign_key_clauses(
            cursor,
            TABLE_NAME
        )

        # Reconstruct column definitions from PRAGMA table_info so column
        # types, nullability, defaults, and primary-key identity are retained.
        column_definitions = []
        primary_key_columns = [
            row[1] for row in table_info if row[5]
        ]

        if primary_key_columns != ["id"]:
            raise RuntimeError(
                "Unexpected candling_sessions primary key. "
                "The migration was stopped without changing the database."
            )

        has_autoincrement = "AUTOINCREMENT" in original_ddl.upper()

        for row in table_info:
            name = row[1]
            column_type = row[2] or ""
            not_null = bool(row[3])
            default_value = row[4]
            is_primary_key = bool(row[5])

            definition = (
                f"{_quote_identifier(name)} {column_type}"
            )

            if not_null:
                definition += " NOT NULL"

            if default_value is not None:
                definition += f" DEFAULT {default_value}"

            if is_primary_key and has_autoincrement:
                definition += " PRIMARY KEY AUTOINCREMENT"

            column_definitions.append(definition)

        table_constraints = []

        if not has_autoincrement:
            table_constraints.append(
                'PRIMARY KEY ("id")'
            )

        table_constraints.extend([
            """
            CONSTRAINT check_candling_session_status
            CHECK (
                status IN (
                    'pending_assignment',
                    'partially_assigned',
                    'assigned',
                    'failed',
                    'no_detections'
                )
            )
            """,
            """
            CONSTRAINT check_candling_detection_count
            CHECK (detection_count >= 0)
            """
        ])

        table_constraints.extend(foreign_key_clauses)

        create_sql = (
            f"CREATE TABLE {_quote_identifier(TEMP_TABLE_NAME)} ("
            + ", ".join(
                column_definitions + table_constraints
            )
            + ")"
        )

        # Foreign-key enforcement must be disabled before BEGIN while the
        # referenced parent table is replaced. It is restored immediately
        # after the migration transaction completes.
        foreign_keys_before = int(
            cursor.execute("PRAGMA foreign_keys").fetchone()[0]
        )

        cursor.execute("PRAGMA foreign_keys = OFF")
        cursor.execute("BEGIN IMMEDIATE")

        cursor.execute(create_sql)

        quoted_columns = ", ".join(
            _quote_identifier(name)
            for name in column_names
        )

        select_expressions = []

        for name in column_names:
            if name == "status":
                select_expressions.append(
                    """
                    CASE
                        WHEN detection_count = 0
                         AND status != 'failed'
                        THEN 'no_detections'
                        ELSE status
                    END
                    """
                )
            else:
                select_expressions.append(
                    _quote_identifier(name)
                )

        select_sql = ", ".join(select_expressions)

        cursor.execute(
            f"""
            INSERT INTO {_quote_identifier(TEMP_TABLE_NAME)}
                ({quoted_columns})
            SELECT {select_sql}
            FROM {_quote_identifier(TABLE_NAME)}
            """
        )

        cursor.execute(
            f"DROP TABLE {_quote_identifier(TABLE_NAME)}"
        )

        cursor.execute(
            f"""
            ALTER TABLE {_quote_identifier(TEMP_TABLE_NAME)}
            RENAME TO {_quote_identifier(TABLE_NAME)}
            """
        )

        for index_sql in explicit_indexes:
            cursor.execute(index_sql)

        for trigger_sql in triggers:
            cursor.execute(trigger_sql)

        # Validate both the parent table and the child table that references
        # it before committing. Any violation rolls the migration back.
        tables_to_check = [TABLE_NAME]

        if _table_exists(cursor, "candling_detections"):
            tables_to_check.append("candling_detections")

        violations = []

        for table_name in tables_to_check:
            violations.extend(
                cursor.execute(
                    f"PRAGMA foreign_key_check({_quote_identifier(table_name)})"
                ).fetchall()
            )

        if violations:
            raise RuntimeError(
                "Foreign-key validation failed during candling migration. "
                "The migration was rolled back. "
                f"Violations: {violations[:10]}"
            )

        raw_connection.commit()

        cursor.execute(
            "PRAGMA foreign_keys = "
            + ("ON" if foreign_keys_before else "OFF")
        )

        return True

    except Exception:
        raw_connection.rollback()

        if foreign_keys_before is not None:
            try:
                cursor.execute(
                    "PRAGMA foreign_keys = "
                    + ("ON" if foreign_keys_before else "OFF")
                )
            except Exception:
                pass

        raise

    finally:
        cursor.close()
        raw_connection.close()
