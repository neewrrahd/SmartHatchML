from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError

from database.candling_session_migration import (
    migrate_candling_session_status
)


def create_legacy_database(database_path):
    engine = create_engine(f"sqlite:///{database_path}")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys = ON")
        cursor.close()

    with engine.begin() as connection:
        connection.exec_driver_sql(
            """
            CREATE TABLE incubation_batches (
                id INTEGER NOT NULL PRIMARY KEY
            )
            """
        )

        connection.exec_driver_sql(
            """
            CREATE TABLE candling_sessions (
                id INTEGER NOT NULL,
                batch_id INTEGER NOT NULL,
                source_image_path VARCHAR(255) NOT NULL,
                annotated_image_path VARCHAR(255),
                results_json_path VARCHAR(255),
                detection_count INTEGER NOT NULL,
                status VARCHAR(30) NOT NULL,
                created_at DATETIME NOT NULL,
                PRIMARY KEY (id),
                CONSTRAINT check_candling_session_status
                    CHECK (
                        status IN (
                            'pending_assignment',
                            'partially_assigned',
                            'assigned',
                            'failed'
                        )
                    ),
                CONSTRAINT check_candling_detection_count
                    CHECK (detection_count >= 0),
                FOREIGN KEY(batch_id)
                    REFERENCES incubation_batches (id)
            )
            """
        )

        connection.exec_driver_sql(
            """
            CREATE TABLE candling_detections (
                id INTEGER NOT NULL PRIMARY KEY,
                session_id INTEGER NOT NULL,
                FOREIGN KEY(session_id)
                    REFERENCES candling_sessions (id)
            )
            """
        )

        connection.exec_driver_sql(
            """
            CREATE INDEX ix_candling_sessions_batch_id
            ON candling_sessions(batch_id)
            """
        )

        connection.exec_driver_sql(
            """
            CREATE TABLE candling_session_audit (
                session_id INTEGER NOT NULL,
                new_status VARCHAR(30) NOT NULL
            )
            """
        )

        connection.exec_driver_sql(
            """
            CREATE TRIGGER trg_candling_session_status_audit
            AFTER UPDATE OF status ON candling_sessions
            BEGIN
                INSERT INTO candling_session_audit (
                    session_id,
                    new_status
                )
                VALUES (NEW.id, NEW.status);
            END
            """
        )

        connection.exec_driver_sql(
            "INSERT INTO incubation_batches (id) VALUES (1)"
        )

        connection.exec_driver_sql(
            """
            INSERT INTO candling_sessions (
                id,
                batch_id,
                source_image_path,
                annotated_image_path,
                results_json_path,
                detection_count,
                status,
                created_at
            )
            VALUES
                (
                    10, 1, 'source-10.jpg', NULL, NULL,
                    0, 'pending_assignment', '2026-12-13 10:00:00'
                ),
                (
                    11, 1, 'source-11.jpg', NULL, NULL,
                    1, 'assigned', '2026-12-13 10:01:00'
                ),
                (
                    12, 1, 'source-12.jpg', NULL, NULL,
                    0, 'failed', '2026-12-13 10:02:00'
                )
            """
        )

        connection.exec_driver_sql(
            """
            INSERT INTO candling_detections (id, session_id)
            VALUES (101, 11)
            """
        )

    return engine


def test_migration_preserves_sessions_and_updates_zero_detection_status(
    tmp_path
):
    engine = create_legacy_database(
        tmp_path / "legacy_candling.db"
    )

    try:
        assert migrate_candling_session_status(engine) is True

        with engine.connect() as connection:
            sessions = connection.execute(
                text(
                    """
                    SELECT id, detection_count, status, created_at
                    FROM candling_sessions
                    ORDER BY id
                    """
                )
            ).all()

            assert sessions == [
                (10, 0, "no_detections", "2026-12-13 10:00:00"),
                (11, 1, "assigned", "2026-12-13 10:01:00"),
                (12, 0, "failed", "2026-12-13 10:02:00")
            ]

            detections = connection.execute(
                text(
                    "SELECT id, session_id FROM candling_detections"
                )
            ).all()

            assert detections == [(101, 11)]

            index_exists = connection.execute(
                text(
                    """
                    SELECT 1 FROM sqlite_master
                    WHERE type='index'
                      AND name='ix_candling_sessions_batch_id'
                    """
                )
            ).first()

            trigger_exists = connection.execute(
                text(
                    """
                    SELECT 1 FROM sqlite_master
                    WHERE type='trigger'
                      AND name='trg_candling_session_status_audit'
                    """
                )
            ).first()

            assert index_exists is not None
            assert trigger_exists is not None

            assert connection.exec_driver_sql(
                "PRAGMA foreign_keys"
            ).scalar_one() == 1

            foreign_key_violations = connection.exec_driver_sql(
                'PRAGMA foreign_key_check("candling_sessions")'
            ).all()

            child_foreign_key_violations = connection.exec_driver_sql(
                'PRAGMA foreign_key_check("candling_detections")'
            ).all()

            assert foreign_key_violations == []
            assert child_foreign_key_violations == []

        # The migration is idempotent.
        assert migrate_candling_session_status(engine) is False

        with engine.begin() as connection:
            connection.execute(
                text(
                    """
                    UPDATE candling_sessions
                    SET status = 'partially_assigned'
                    WHERE id = 11
                    """
                )
            )

            audit = connection.execute(
                text(
                    """
                    SELECT session_id, new_status
                    FROM candling_session_audit
                    """
                )
            ).all()

            assert audit == [(11, "partially_assigned")]

            connection.execute(
                text(
                    """
                    INSERT INTO candling_sessions (
                        id, batch_id, source_image_path,
                        annotated_image_path, results_json_path,
                        detection_count, status, created_at
                    )
                    VALUES (
                        13, 1, 'source-13.jpg', NULL, NULL,
                        0, 'no_detections', '2026-12-13 10:03:00'
                    )
                    """
                )
            )

        with engine.connect() as connection:
            transaction = connection.begin()

            try:
                connection.execute(
                    text(
                        """
                        INSERT INTO candling_sessions (
                            id, batch_id, source_image_path,
                            annotated_image_path, results_json_path,
                            detection_count, status, created_at
                        )
                        VALUES (
                            14, 1, 'source-14.jpg', NULL, NULL,
                            0, 'invalid_status', '2026-12-13 10:04:00'
                        )
                        """
                    )
                )
            except IntegrityError:
                transaction.rollback()
            else:
                transaction.rollback()
                raise AssertionError(
                    "The candling session CHECK constraint accepted "
                    "an invalid status."
                )

    finally:
        engine.dispose()
