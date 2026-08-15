"""
SmartHatch Automatic Candling Sequence

Current mode:
    Mock candling LEDs
    Mock Raspberry Pi Camera

Future mode:
    Real MOSFET-controlled candling LEDs
    Raspberry Pi Camera Module
"""

from time import sleep
from datetime import datetime

from camera.capture import capture_image

from candling.lights import (
    light_on,
    light_off,
    all_lights_off
)


CANDLING_BATCHES = [
    "chicken",
    "duck",
    "goose"
]


def run_candling_sequence(
    light_stabilization_seconds=1
):
    """
    Run the SmartHatch batch candling sequence.

    Sequence:
        Chicken LEDs ON
        Capture
        Chicken LEDs OFF

        Duck LEDs ON
        Capture
        Duck LEDs OFF

        Goose LEDs ON
        Capture
        Goose LEDs OFF

    Returns:
        Dictionary containing capture results.
    """

    print()
    print("=================================")
    print(" SmartHatch Candling Sequence")
    print("=================================")

    started_at = datetime.now()

    results = []

    # Safety:
    # ensure everything starts OFF
    all_lights_off()

    try:

        for batch in CANDLING_BATCHES:

            print()
            print(
                f"Starting {batch.capitalize()} batch..."
            )

            # Turn ON corresponding candling LEDs
            light_on(batch)

            # Allow lighting/camera exposure to stabilize
            sleep(
                light_stabilization_seconds
            )

            # Capture image
            capture_result = capture_image(
                batch=batch
            )

            print(
                f"[CAMERA] Captured: "
                f"{capture_result['filename']}"
            )

            # Turn LEDs OFF immediately after capture
            light_off(batch)

            results.append(
                {
                    "batch": batch,
                    "success": True,
                    "image_path":
                        capture_result["image_path"],
                    "filename":
                        capture_result["filename"],
                    "captured_at":
                        capture_result["captured_at"]
                }
            )

    except Exception as error:

        print()
        print(
            f"[ERROR] Candling sequence failed: "
            f"{error}"
        )

        results.append(
            {
                "success": False,
                "error": str(error)
            }
        )

    finally:

        # Important safety behavior:
        # all lights must end OFF
        all_lights_off()

    finished_at = datetime.now()

    print()
    print("=================================")
    print(" Candling Sequence Complete")
    print("=================================")

    print(
        f"Started  : "
        f"{started_at.isoformat(timespec='seconds')}"
    )

    print(
        f"Finished : "
        f"{finished_at.isoformat(timespec='seconds')}"
    )

    print(
        f"Captures : "
        f"{sum(1 for r in results if r.get('success'))}"
    )

    return {
        "success": all(
            result.get("success", False)
            for result in results
        ),
        "started_at":
            started_at.isoformat(
                timespec="seconds"
            ),
        "finished_at":
            finished_at.isoformat(
                timespec="seconds"
            ),
        "captures": results
    }


if __name__ == "__main__":

    run_candling_sequence()