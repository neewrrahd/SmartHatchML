"""Add thermostat fields to existing SQLite databases without dropping tables."""
from sqlalchemy import inspect


def migrate_controller_setpoint(engine):
    with engine.begin() as connection:
        columns = {c["name"] for c in inspect(connection).get_columns(
            "controller_control_state"
        )}
        missing = {"manual_target_c", "acknowledged_target_c"} - columns
        if not missing:
            return
        if engine.dialect.name != "sqlite":
            raise RuntimeError("Thermostat migration requires SQLite or an explicit migration.")
        # Explicit transaction makes both ALTERs and the state reset atomic in SQLite.
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        if "manual_target_c" in missing:
            connection.exec_driver_sql(
                "ALTER TABLE controller_control_state ADD COLUMN "
                "manual_target_c FLOAT NOT NULL DEFAULT 37.5 "
                "CHECK (manual_target_c BETWEEN 30.0 AND 38.0)"
            )
        if "acknowledged_target_c" in missing:
            connection.exec_driver_sql(
                "ALTER TABLE controller_control_state ADD COLUMN acknowledged_target_c FLOAT"
            )
        # Old firmware used unrestricted manual ON. Do not retain that request.
        connection.exec_driver_sql(
            "UPDATE controller_control_state SET manual_command='off', "
            "version=version+1, acknowledged_target_c=NULL, "
            "updated_at=CURRENT_TIMESTAMP"
        )
