"""
SmartHatch Independent Incubation Tracking Regression Test.

Uses an isolated temporary SQLite database.
Does not modify real SmartHatch incubation records.
"""

import sqlite3
import tempfile

from datetime import datetime, timedelta
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

import scripts.init_database as setup
import egg_management.manager as manager
import egg_history.history as history
import incubation.schedule as schedule
import incubation.reminders as reminders

dashboard = import_module("dashboard.app")


def main():

    print("=== SmartHatch Incubation Tracking Regression Test ===")

    with tempfile.TemporaryDirectory(
        prefix="smarthatch_tracking_"
    ) as folder:

        db = Path(folder) / "test.db"

        with (
            patch.object(setup, "DB_PATH", db),
            patch.object(manager, "DB_PATH", db),
            patch.object(history, "DB_PATH", db),
            patch.object(schedule, "DB_PATH", db),
            patch.object(dashboard, "DB_PATH", db)
        ):

            setup.initialize_database()

            manager.insert_egg("C01")
            manager.insert_egg("D01")

            chicken_id = manager.get_slot("C01")["egg_session_id"]
            duck_id = manager.get_slot("D01")["egg_session_id"]

            assert chicken_id != duck_id
            print("PASS: Independent egg sessions created")

            older_date = (
                datetime.now()
                - timedelta(days=6, hours=1)
            ).isoformat(timespec="seconds")

            with sqlite3.connect(db) as conn:
                conn.execute(
                    "UPDATE eggs SET date_inserted=? "
                    "WHERE slot_id='C01'",
                    (older_date,)
                )

                conn.execute(
                    "UPDATE egg_sessions SET inserted_at=? "
                    "WHERE egg_session_id=?",
                    (older_date, chicken_id)
                )

            active = {
                item["slot_id"]: item
                for item in schedule.get_active_egg_schedules()
            }

            assert active["C01"]["current_day"] == 7
            assert active["D01"]["current_day"] == 1

            print("PASS: Day 7 and Day 1 tracked independently")

            generated = reminders.get_smart_reminders()

            assert any(
                item["slot_id"] == "C01"
                and item["reminder_type"] == "candling"
                for item in generated
            )

            print("PASS: Independent candling reminder generated")

            client = dashboard.app.test_client()
            response = client.get("/")

            assert response.status_code == 200
            assert (
                "C01 candling is due today"
                in response.get_data(as_text=True)
            )

            print("PASS: Candling reminder appears on dashboard")

            manager.replace_egg("D01")

            new_duck_id = manager.get_slot("D01")["egg_session_id"]

            assert new_duck_id != duck_id
            assert manager.get_slot("D01")["incubation_day"] == 1
            assert manager.get_slot("C01")["egg_session_id"] == chicken_id

            active = {
                item["slot_id"]: item
                for item in schedule.get_active_egg_schedules()
            }

            assert active["C01"]["current_day"] == 7

            print("PASS: Replacement does not reset older egg")

            old_duck = history.get_egg_history("D01", duck_id)

            assert old_duck["end_reason"] == "replaced"
            assert old_duck["session_status"] == "ended"

            print("PASS: Replaced egg history preserved")

            manager.remove_egg("C01")

            old_chicken = history.get_egg_history(
                "C01", chicken_id
            )

            assert old_chicken["end_reason"] == "removed"
            assert manager.get_slot("C01")["development_status"] == "Empty"

            print("PASS: Removed egg history preserved")

            response = client.get("/egg/C01/history")

            assert response.status_code == 200
            assert "Egg Removed" in response.get_data(
                as_text=True
            )

            print("PASS: Archived history available on dashboard")

    print("\nALL INCUBATION TRACKING REGRESSION CHECKS PASSED")
    print("Real SmartHatch database was not modified.")


if __name__ == "__main__":
    main()
