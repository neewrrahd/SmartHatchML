from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, text

from database.candling_interlock_migration import (
    migrate_candling_interlock_protocol,
)


def create_legacy_table(engine):
    with engine.begin() as connection:
        connection.exec_driver_sql(
            """
            CREATE TABLE candling_interlock_state (
                id INTEGER PRIMARY KEY,
                request_id VARCHAR(64),
                requested_inhibit BOOLEAN NOT NULL DEFAULT 0,
                requested_until DATETIME,
                acknowledged_request_id VARCHAR(64),
                acknowledged_inhibit BOOLEAN,
                acknowledged_device_id VARCHAR(64),
                heater_output_command_off BOOLEAN,
                updated_at DATETIME,
                acknowledged_at DATETIME
            )
            """
        )


def test_migration_preserves_active_legacy_inhibit_after_expiry():
    engine = create_engine("sqlite:///:memory:")
    create_legacy_table(engine)

    expired = datetime.now(timezone.utc) - timedelta(hours=1)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO candling_interlock_state "
                "(id, request_id, requested_inhibit, requested_until) "
                "VALUES (1, :request_id, 1, :requested_until)"
            ),
            {
                "request_id": "a" * 32,
                "requested_until": expired.isoformat(),
            },
        )

    migrate_candling_interlock_protocol(engine)

    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT request_id, revision, requested_inhibit, "
                "requested_until, acknowledged_revision "
                "FROM candling_interlock_state WHERE id=1"
            )
        ).mappings().one()

    assert row["request_id"] == "a" * 32
    assert row["revision"] == 1
    assert bool(row["requested_inhibit"]) is True
    assert row["requested_until"] is None
    assert row["acknowledged_revision"] is None
    engine.dispose()


def test_migration_creates_revision_and_request_id_for_legacy_empty_row():
    engine = create_engine("sqlite:///:memory:")
    create_legacy_table(engine)

    with engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO candling_interlock_state (id, requested_inhibit) "
            "VALUES (1, 0)"
        )

    migrate_candling_interlock_protocol(engine)

    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT request_id, revision, requested_inhibit "
                "FROM candling_interlock_state WHERE id=1"
            )
        ).mappings().one()

    assert isinstance(row["request_id"], str)
    assert len(row["request_id"]) == 32
    assert row["revision"] == 1
    assert bool(row["requested_inhibit"]) is True
    engine.dispose()



def test_repeated_migration_preserves_protocol_v2_acknowledgement():
    engine = create_engine("sqlite:///:memory:")
    create_legacy_table(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO candling_interlock_state "
                "(id, request_id, requested_inhibit) "
                "VALUES (1, :request_id, 0)"
            ),
            {"request_id": "b" * 32},
        )

    migrate_candling_interlock_protocol(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE candling_interlock_state "
                "SET acknowledged_revision = 1"
            )
        )

    migrate_candling_interlock_protocol(engine)

    with engine.connect() as connection:
        acknowledged_revision = connection.execute(
            text(
                "SELECT acknowledged_revision FROM candling_interlock_state "
                "WHERE id=1"
            )
        ).scalar_one()

    assert acknowledged_revision == 1
    engine.dispose()
