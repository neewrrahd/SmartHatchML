#!/usr/bin/env python3
"""Manually recover a latched candling interlock after LED-OFF verification."""

import sys
from time import monotonic, sleep

from app import create_app
from app.config import Config
from app.services.controller_service import (
    get_candling_interlock_state,
    release_candling_heater_inhibit,
    serialize_candling_interlock_state,
)
from database.database import db


class RecoveryConfig(Config):
    # Never claim or toggle GPIO from the recovery utility itself.
    CANDLING_LED_ENABLED = False


def main():
    app = create_app(RecoveryConfig)

    with app.app_context():
        state = get_candling_interlock_state()
        snapshot = serialize_candling_interlock_state(state)

        print("SMARTHATCHML CANDLING INTERLOCK RECOVERY")
        print("---------------------------------------")
        print(f"Request ID: {state.request_id}")
        print(f"Revision:   {state.revision}")
        print(f"Inhibit:    {snapshot['inhibit']}")

        if not state.requested_inhibit:
            print("No active candling inhibit is latched. Nothing to recover.")
            return 0

        print()
        print("IMPORTANT:")
        print("1. Inspect the physical 12V candling LED strip.")
        print("2. Verify that every candling LED is actually OFF.")
        print("3. If the LEDs remain ON or you cannot verify them, STOP.")
        print("4. Do not use this recovery to bypass an unresolved hardware fault.")
        print()

        expected = f"RELEASE {state.request_id}"
        supplied = input(
            "After physically verifying LED-OFF, type exactly:\n"
            f"{expected}\n> "
        ).strip()

        if supplied != expected:
            print("Confirmation did not match. Interlock remains latched.")
            return 2

        released = release_candling_heater_inhibit(
            state.request_id,
            led_off_command_confirmed=True,
        )
        if released is False:
            print("Request ID changed. Interlock was not released.")
            return 3

        print()
        print(f"Release requested at revision {released.revision}.")
        print("Waiting up to 10 seconds for ESP32 acknowledgement...")

        deadline = monotonic() + 10.0
        while monotonic() < deadline:
            db.session.expire_all()
            current = get_candling_interlock_state()
            current_snapshot = serialize_candling_interlock_state(current)

            if (
                current.revision == released.revision
                and current_snapshot["inhibit"] is False
                and current_snapshot["acknowledged"] is True
            ):
                print("[PASS] ESP32 acknowledged the release revision.")
                print("The controller is synchronized with the Raspberry Pi.")
                return 0

            db.session.rollback()
            sleep(0.25)

        print("[WARNING] ESP32 release acknowledgement was not received.")
        print("The server's desired state is released, but verify controller")
        print("connectivity and firmware synchronization before any heater use.")
        return 4


if __name__ == "__main__":
    sys.exit(main())
