"""
SmartHatch Incubation Schedule Engine

Responsibilities:
- Calculate the current incubation day
- Determine the next candling schedule
- Detect candling due today
- Detect lockdown period
- Calculate expected hatch day
- Generate simple reminders

Schedule values are kept in one configuration
dictionary so they can easily be adjusted later.
"""

from datetime import datetime
from pathlib import Path
import sqlite3


PROJECT_DIR = Path.home() / "SmartHatchML"

DB_PATH = (
    PROJECT_DIR
    / "metadata"
    / "smarthatch.db"
)


# =========================================================
# INCUBATION PROFILES
#
# These values are currently software-development defaults.
# They can be changed later after final biological/protocol
# validation without changing the rest of the program.
# =========================================================

INCUBATION_PROFILES = {

    "Chicken": {
        "expected_hatch_day": 21,
        "lockdown_day": 18,
        "candling_days": [
            7,
            14,
            18
        ]
    },

    "Duck": {
        "expected_hatch_day": 28,
        "lockdown_day": 25,
        "candling_days": [
            7,
            14,
            21,
            25
        ]
    },

    "Goose": {
        "expected_hatch_day": 30,
        "lockdown_day": 27,
        "candling_days": [
            7,
            14,
            21,
            27
        ]
    }
}


def calculate_current_day(date_inserted):
    """
    Calculate incubation day from the insertion timestamp.

    Day of insertion = Day 1.
    """

    if not date_inserted:
        return 0

    try:

        inserted = datetime.fromisoformat(
            date_inserted
        )

    except ValueError:

        return 0


    elapsed = datetime.now() - inserted

    return max(
        elapsed.days + 1,
        1
    )


def get_next_candling_day(
    current_day,
    candling_days
):
    """
    Find the next scheduled candling day.

    Returns:
        int or None
    """

    for day in candling_days:

        if day >= current_day:
            return day

    return None


def get_incubation_schedule(
    egg_type,
    date_inserted,
    current_day=None
):
    """
    Generate incubation schedule information
    for one active egg.

    Args:
        egg_type:
            Chicken, Duck, or Goose.

        date_inserted:
            ISO timestamp from the database.

        current_day:
            Optional manually supplied day.
            If omitted, it is calculated automatically.

    Returns:
        Dictionary containing schedule information.
    """

    profile = INCUBATION_PROFILES.get(
        egg_type
    )

    if profile is None:

        raise ValueError(
            f"No incubation profile exists "
            f"for egg type: {egg_type}"
        )


    if current_day is None:

        current_day = calculate_current_day(
            date_inserted
        )


    expected_hatch_day = profile[
        "expected_hatch_day"
    ]

    lockdown_day = profile[
        "lockdown_day"
    ]

    candling_days = profile[
        "candling_days"
    ]


    # =====================================================
    # CANDLING
    # =====================================================

    next_candling_day = get_next_candling_day(
        current_day,
        candling_days
    )


    candling_due_today = (
        current_day in candling_days
    )


    if next_candling_day is not None:

        days_until_candling = (
            next_candling_day
            - current_day
        )

    else:

        days_until_candling = None


    # =====================================================
    # LOCKDOWN
    # =====================================================

    days_until_lockdown = (
        lockdown_day
        - current_day
    )


    lockdown_due_today = (
        current_day == lockdown_day
    )


    in_lockdown = (
        current_day >= lockdown_day
        and current_day <= expected_hatch_day
    )


    # =====================================================
    # HATCH
    # =====================================================

    days_until_hatch = (
        expected_hatch_day
        - current_day
    )


    hatch_due_today = (
        current_day == expected_hatch_day
    )


    overdue = (
        current_day > expected_hatch_day
    )


    # =====================================================
    # INCUBATION PHASE
    # =====================================================

    if overdue:

        phase = "Overdue"

    elif hatch_due_today:

        phase = "Expected Hatch"

    elif in_lockdown:

        phase = "Lockdown"

    else:

        phase = "Incubating"


    # =====================================================
    # REMINDERS
    # =====================================================

    reminders = []


    if candling_due_today:

        reminders.append(
            f"Candling due today "
            f"(Day {current_day})."
        )


    elif (
        next_candling_day is not None
        and days_until_candling is not None
        and 0 < days_until_candling <= 2
    ):

        reminders.append(
            f"Candling in "
            f"{days_until_candling} day(s) "
            f"on Day {next_candling_day}."
        )


    if lockdown_due_today:

        reminders.append(
            f"Lockdown begins today "
            f"(Day {lockdown_day})."
        )


    elif (
        0 < days_until_lockdown <= 2
    ):

        reminders.append(
            f"Lockdown begins in "
            f"{days_until_lockdown} day(s) "
            f"on Day {lockdown_day}."
        )


    if hatch_due_today:

        reminders.append(
            "Expected hatch day is today."
        )


    elif (
        0 < days_until_hatch <= 2
    ):

        reminders.append(
            f"Expected hatch in "
            f"{days_until_hatch} day(s)."
        )


    if overdue:

        reminders.append(
            f"Expected hatch day has passed "
            f"by {current_day - expected_hatch_day} "
            f"day(s). Inspect the egg."
        )


    return {

        "egg_type":
            egg_type,

        "current_day":
            current_day,

        "phase":
            phase,

        "candling_days":
            candling_days,

        "next_candling_day":
            next_candling_day,

        "days_until_candling":
            days_until_candling,

        "candling_due_today":
            candling_due_today,

        "lockdown_day":
            lockdown_day,

        "days_until_lockdown":
            days_until_lockdown,

        "lockdown_due_today":
            lockdown_due_today,

        "in_lockdown":
            in_lockdown,

        "expected_hatch_day":
            expected_hatch_day,

        "days_until_hatch":
            days_until_hatch,

        "hatch_due_today":
            hatch_due_today,

        "overdue":
            overdue,

        "reminders":
            reminders
    }


def get_active_egg_schedules():
    """
    Return schedule information for every
    currently occupied egg slot.
    """

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row


    rows = conn.execute("""
        SELECT
            slot_id,
            egg_type,
            date_inserted,
            egg_session_id
        FROM eggs
        WHERE development_status != 'Empty'
          AND egg_session_id IS NOT NULL
        ORDER BY slot_id
    """).fetchall()


    conn.close()


    schedules = []


    for row in rows:

        schedule = get_incubation_schedule(
            egg_type=row["egg_type"],
            date_inserted=row["date_inserted"]
        )


        schedule["slot_id"] = (
            row["slot_id"]
        )

        schedule["egg_session_id"] = (
            row["egg_session_id"]
        )


        schedules.append(
            schedule
        )


    return schedules


if __name__ == "__main__":

    print(
        "=== SmartHatch Incubation Schedule ==="
    )

    print()


    schedules = get_active_egg_schedules()


    if not schedules:

        print(
            "No active eggs."
        )


    for schedule in schedules:

        print(
            f"{schedule['slot_id']} "
            f"- {schedule['egg_type']}"
        )

        print(
            f"Day              : "
            f"{schedule['current_day']}"
        )

        print(
            f"Phase            : "
            f"{schedule['phase']}"
        )

        print(
            f"Next Candling    : "
            f"{schedule['next_candling_day']}"
        )

        print(
            f"Lockdown Day     : "
            f"{schedule['lockdown_day']}"
        )

        print(
            f"Expected Hatch   : "
            f"{schedule['expected_hatch_day']}"
        )


        if schedule["reminders"]:

            print(
                "Reminders:"
            )

            for reminder in schedule[
                "reminders"
            ]:

                print(
                    f"  - {reminder}"
                )


        else:

            print(
                "Reminders         : None"
            )


        print()