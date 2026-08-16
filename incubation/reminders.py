"""
SmartHatch Smart Reminder Engine

Collects incubation events from all active eggs
and converts them into structured dashboard reminders.

Reminder types:
- Candling
- Lockdown
- Expected Hatch
- Overdue / Inspection
"""

from incubation.schedule import (
    get_active_egg_schedules
)


def get_smart_reminders():
    """
    Generate reminders for all active eggs.

    Returns:
        List of dictionaries.

    Each reminder contains:
        slot_id
        egg_type
        current_day
        reminder_type
        priority
        message
        action
    """

    schedules = get_active_egg_schedules()

    reminders = []


    for schedule in schedules:

        slot_id = schedule["slot_id"]
        egg_type = schedule["egg_type"]
        current_day = schedule["current_day"]


        # =================================================
        # OVERDUE
        # =================================================

        if schedule["overdue"]:

            days_overdue = (
                current_day
                - schedule["expected_hatch_day"]
            )

            reminders.append({
                "slot_id": slot_id,
                "egg_type": egg_type,
                "current_day": current_day,

                "reminder_type": "overdue",
                "priority": 1,

                "message": (
                    f"{slot_id} expected hatch day "
                    f"has passed by {days_overdue} "
                    f"day(s). Inspect the egg."
                ),

                "action": "inspect"
            })


        # =================================================
        # EXPECTED HATCH TODAY
        # =================================================

        if schedule["hatch_due_today"]:

            reminders.append({
                "slot_id": slot_id,
                "egg_type": egg_type,
                "current_day": current_day,

                "reminder_type": "hatch",
                "priority": 1,

                "message": (
                    f"{slot_id} has reached its "
                    f"expected hatch day."
                ),

                "action": "inspect"
            })


        # =================================================
        # HATCH APPROACHING
        # =================================================

        elif (
            not schedule["overdue"]
            and schedule["days_until_hatch"] is not None
            and 0 < schedule["days_until_hatch"] <= 2
        ):

            days = schedule["days_until_hatch"]

            reminders.append({
                "slot_id": slot_id,
                "egg_type": egg_type,
                "current_day": current_day,

                "reminder_type": "hatch_soon",
                "priority": 2,

                "message": (
                    f"{slot_id} expected hatch "
                    f"in {days} day(s)."
                ),

                "action": None
            })


        # =================================================
        # LOCKDOWN TODAY
        # =================================================

        if schedule["lockdown_due_today"]:

            reminders.append({
                "slot_id": slot_id,
                "egg_type": egg_type,
                "current_day": current_day,

                "reminder_type": "lockdown",
                "priority": 1,

                "message": (
                    f"{slot_id} lockdown begins today "
                    f"(Day {schedule['lockdown_day']})."
                ),

                "action": None
            })


        # =================================================
        # LOCKDOWN APPROACHING
        # =================================================

        elif (
            schedule["days_until_lockdown"] is not None
            and 0 < schedule["days_until_lockdown"] <= 2
        ):

            days = schedule["days_until_lockdown"]

            reminders.append({
                "slot_id": slot_id,
                "egg_type": egg_type,
                "current_day": current_day,

                "reminder_type": "lockdown_soon",
                "priority": 2,

                "message": (
                    f"{slot_id} lockdown begins "
                    f"in {days} day(s) "
                    f"on Day {schedule['lockdown_day']}."
                ),

                "action": None
            })


        # =================================================
        # CANDLING TODAY
        # =================================================

        if schedule["candling_due_today"]:

            reminders.append({
                "slot_id": slot_id,
                "egg_type": egg_type,
                "current_day": current_day,

                "reminder_type": "candling",
                "priority": 1,

                "message": (
                    f"{slot_id} candling is due today "
                    f"(Day {current_day})."
                ),

                "action": "candling"
            })


        # =================================================
        # CANDLING APPROACHING
        # =================================================

        elif (
            schedule["next_candling_day"] is not None
            and schedule["days_until_candling"] is not None
            and 0 < schedule["days_until_candling"] <= 2
        ):

            days = schedule["days_until_candling"]

            reminders.append({
                "slot_id": slot_id,
                "egg_type": egg_type,
                "current_day": current_day,

                "reminder_type": "candling_soon",
                "priority": 2,

                "message": (
                    f"{slot_id} candling in "
                    f"{days} day(s) "
                    f"on Day "
                    f"{schedule['next_candling_day']}."
                ),

                "action": None
            })


    # Highest priority first.
    # If priorities match, sort by slot ID.

    reminders.sort(
        key=lambda reminder: (
            reminder["priority"],
            reminder["slot_id"]
        )
    )


    return reminders


if __name__ == "__main__":

    print(
        "=== SmartHatch Smart Reminders ==="
    )

    print()

    reminders = get_smart_reminders()


    if not reminders:

        print(
            "No active reminders."
        )


    else:

        for reminder in reminders:

            print(
                f"[Priority "
                f"{reminder['priority']}] "
                f"{reminder['message']}"
            )