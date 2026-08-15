"""
SmartHatch Candling Light Controller

Current mode:
    Mock LED control.

Future mode:
    Raspberry Pi GPIO -> MOSFET drivers ->
    Chicken / Duck / Goose candling LED batches.
"""


VALID_BATCHES = {
    "chicken",
    "duck",
    "goose"
}


def validate_batch(batch):
    """
    Make sure the requested candling batch is valid.
    """

    batch = str(batch).lower()

    if batch not in VALID_BATCHES:
        raise ValueError(
            f"Invalid candling batch: {batch}"
        )

    return batch


def light_on(batch):
    """
    Turn ON the candling LEDs for one egg batch.

    Currently only simulates the action.
    """

    batch = validate_batch(batch)

    print(
        f"[MOCK LED] "
        f"{batch.capitalize()} candling lights: ON"
    )

    return {
        "batch": batch,
        "state": "ON",
        "mode": "mock"
    }


def light_off(batch):
    """
    Turn OFF the candling LEDs for one egg batch.

    Currently only simulates the action.
    """

    batch = validate_batch(batch)

    print(
        f"[MOCK LED] "
        f"{batch.capitalize()} candling lights: OFF"
    )

    return {
        "batch": batch,
        "state": "OFF",
        "mode": "mock"
    }


def all_lights_off():
    """
    Safety function.

    Later this will ensure all three MOSFET
    channels are switched OFF.
    """

    print(
        "[MOCK LED] All candling lights: OFF"
    )

    return {
        "state": "OFF",
        "mode": "mock"
    }


if __name__ == "__main__":

    print("SmartHatch Candling Light Test")
    print("-----------------------------")

    light_on("chicken")
    light_off("chicken")

    light_on("duck")
    light_off("duck")

    light_on("goose")
    light_off("goose")

    all_lights_off()