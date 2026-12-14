"""SQLite migration for persistent candling interlock protocol v2."""

from uuid import uuid4

from sqlalchemy import inspect, text


def migrate_candling_interlock_protocol(engine):
    """Add revision tracking and remove legacy time-based expiry semantics.

    Existing active inhibits are deliberately preserved. If an old row says
    ``requested_inhibit=True`` even though its legacy timestamp has elapsed,
    migration keeps it active and clears only the obsolete timestamp. This is
    the fail-closed choice; an operator must verify the LED is OFF before
    explicitly recovering that latch.
    """
    with engine.begin() as connection:
        inspector = inspect(connection)
        if not inspector.has_table("candling_interlock_state"):
            return

        columns = {
            column["name"]
            for column in inspector.get_columns("candling_interlock_state")
        }

        missing = {"revision", "acknowledged_revision"} - columns
        if missing and engine.dialect.name != "sqlite":
            raise RuntimeError(
                "Candling interlock protocol migration currently requires "
                "SQLite or an explicit database-specific migration."
            )

        revision_added = "revision" not in columns
        acknowledged_revision_added = "acknowledged_revision" not in columns

        if revision_added:
            connection.exec_driver_sql(
                "ALTER TABLE candling_interlock_state "
                "ADD COLUMN revision INTEGER NOT NULL DEFAULT 1"
            )

        if acknowledged_revision_added:
            connection.exec_driver_sql(
                "ALTER TABLE candling_interlock_state "
                "ADD COLUMN acknowledged_revision INTEGER"
            )

        # Clear old acknowledgements only when the schema first gains protocol
        # v2 revision tracking. Do not invalidate a valid acknowledgement on
        # every ordinary Flask application restart.
        clear_acknowledgement = (
            ", acknowledged_revision = NULL"
            if revision_added or acknowledged_revision_added
            else ""
        )
        connection.execute(
            text(
                "UPDATE candling_interlock_state "
                "SET revision = CASE WHEN revision IS NULL OR revision < 1 "
                "THEN 1 ELSE revision END, "
                "requested_until = NULL"
                + clear_acknowledgement
            )
        )

        rows = connection.execute(
            text(
                "SELECT id, request_id FROM candling_interlock_state "
                "WHERE request_id IS NULL OR request_id = ''"
            )
        ).mappings().all()

        for row in rows:
            connection.execute(
                text(
                    "UPDATE candling_interlock_state "
                    "SET request_id = :request_id, "
                    "requested_inhibit = 1, "
                    "acknowledged_request_id = NULL, "
                    "acknowledged_revision = NULL, "
                    "acknowledged_inhibit = NULL, "
                    "acknowledged_device_id = NULL, "
                    "heater_output_command_off = NULL, "
                    "acknowledged_at = NULL "
                    "WHERE id = :row_id"
                ),
                {
                    "request_id": uuid4().hex,
                    "row_id": row["id"],
                },
            )
