"""
SmartHatch Automatic Candling Sequence

Current mode:
    Mock candling LEDs
    Mock Raspberry Pi Camera
    Automatic individual egg cropping

Future mode:
    Real MOSFET-controlled candling LEDs
    Raspberry Pi Camera Module
    Real calibrated egg crop coordinates
"""

from time import sleep
from datetime import datetime

from camera.capture import capture_image

from candling.lights import (
    light_on,
    light_off,
    all_lights_off
)

from image_processing.cropper import crop_batch_image


CANDLING_BATCHES = [
    "chicken",
    "duck",
    "goose"
]


def run_candling_sequence(
    light_stabilization_seconds=1
):
    """
    Run the complete SmartHatch candling sequence.

    For each batch:

        Lights ON
            ↓
        Capture batch image
            ↓
        Crop into 10 individual egg images
            ↓
        Lights OFF

    Returns:
        Dictionary containing batch capture and crop results.
    """

    print()
    print("=================================")
    print(" SmartHatch Candling Sequence")
    print("=================================")

    started_at = datetime.now()

    results = []

    # Safety:
    # always begin with every candling light OFF.
    all_lights_off()

    for batch in CANDLING_BATCHES:

        print()
        print(
            f"Starting {batch.capitalize()} batch..."
        )

        batch_result = {
            "batch": batch,
            "success": False
        }

        try:

            # ------------------------------------------
            # TURN BATCH LIGHTS ON
            # ------------------------------------------

            light_on(batch)

            # Allow lighting and future camera exposure
            # to stabilize.
            sleep(
                light_stabilization_seconds
            )

            # ------------------------------------------
            # CAPTURE BATCH IMAGE
            # ------------------------------------------

            capture_result = capture_image(
                batch=batch
            )

            print(
                f"[CAMERA] Captured: "
                f"{capture_result['filename']}"
            )

            # ------------------------------------------
            # CROP INTO 10 INDIVIDUAL EGGS
            # ------------------------------------------

            crop_result = crop_batch_image(
                capture_result["image_path"],
                batch
            )

            print(
                f"[CROPPER] "
                f"{crop_result['crop_count']} "
                f"{batch.capitalize()} egg crops created"
            )

            for crop in crop_result["crops"]:

                print(
                    f"          "
                    f"{crop['slot_id']} "
                    f"→ {crop['filename']}"
                )

            batch_result = {
                "batch": batch,
                "success": True,

                "image_path":
                    capture_result["image_path"],

                "filename":
                    capture_result["filename"],

                "captured_at":
                    capture_result["captured_at"],

                "crop_count":
                    crop_result["crop_count"],

                "crops":
                    crop_result["crops"]
            }

        except Exception as error:

            print(
                f"[ERROR] "
                f"{batch.capitalize()} batch failed: "
                f"{error}"
            )

            batch_result = {
                "batch": batch,
                "success": False,
                "error": str(error),
                "crop_count": 0,
                "crops": []
            }

        finally:

            # Important:
            # turn this batch OFF even if capture
            # or cropping fails.
            try:
                light_off(batch)

            except Exception as light_error:

                print(
                    f"[WARNING] Could not turn off "
                    f"{batch} lights: "
                    f"{light_error}"
                )

        results.append(
            batch_result
        )

    # Final safety shutdown
    all_lights_off()

    finished_at = datetime.now()

    successful_batches = sum(
        1
        for result in results
        if result.get("success")
    )

    total_crops = sum(
        result.get("crop_count", 0)
        for result in results
    )

    print()
    print("=================================")
    print(" Candling Sequence Complete")
    print("=================================")

    print(
        f"Started      : "
        f"{started_at.isoformat(timespec='seconds')}"
    )

    print(
        f"Finished     : "
        f"{finished_at.isoformat(timespec='seconds')}"
    )

    print(
        f"Batch Captures: "
        f"{successful_batches} / 3"
    )

    print(
        f"Egg Crops    : "
        f"{total_crops} / 30"
    )

    return {
        "success": successful_batches == 3,
        "started_at":
            started_at.isoformat(
                timespec="seconds"
            ),
        "finished_at":
            finished_at.isoformat(
                timespec="seconds"
            ),
        "successful_batches":
            successful_batches,
        "total_crops":
            total_crops,
        "captures":
            results
    }


if __name__ == "__main__":

    run_candling_sequence()