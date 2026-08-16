"""
SmartHatch Automatic Candling Sequence

Current mode:
    Mock candling LEDs
    Mock Raspberry Pi Camera
    Automatic individual egg cropping
    Mock candling ML inference
    SQLite prediction storage

Important behavior:
    Empty egg slots are cropped but are NOT sent
    to the ML model.

Future mode:
    Real MOSFET-controlled candling LEDs
    Raspberry Pi Camera Module
    Calibrated crop coordinates
    Real trained candling model
"""

import sqlite3

from time import sleep
from datetime import datetime
from pathlib import Path

from camera.capture import capture_image

from candling.lights import (
    light_on,
    light_off,
    all_lights_off
)

from image_processing.cropper import (
    crop_batch_image
)

from ml.candling_inference import (
    predict_candling
)

from ml.prediction_store import (
    save_ml_prediction
)

from candling.decision import (
    apply_candling_decision
)


PROJECT_DIR = Path.home() / "SmartHatchML"

DB_PATH = (
    PROJECT_DIR
    / "metadata"
    / "smarthatch.db"
)


CANDLING_BATCHES = [
    "chicken",
    "duck",
    "goose"
]


def get_occupied_slots():
    """
    Return a set containing all currently occupied
    SmartHatch egg slots.

    A slot is considered occupied when its
    development_status is not 'Empty'.
    """

    conn = sqlite3.connect(DB_PATH)

    rows = conn.execute("""
        SELECT slot_id
        FROM eggs
        WHERE development_status != 'Empty'
    """).fetchall()

    conn.close()

    return {
        row[0]
        for row in rows
    }


def run_candling_sequence(
    light_stabilization_seconds=1
):
    """
    Run the complete SmartHatch candling workflow.

    For every species batch:

        Lights ON
            ↓
        Capture batch image
            ↓
        Crop 10 tray positions
            ↓
        Check if each slot is occupied
            ↓
        Occupied → Run ML
        Empty    → Skip ML
            ↓
        Save valid predictions
            ↓
        Lights OFF
    """

    print()
    print("=================================")
    print(" SmartHatch Candling Sequence")
    print("=================================")

    started_at = datetime.now()

    results = []

    occupied_slots = get_occupied_slots()

    print()
    print(
        f"Occupied egg slots: "
        f"{len(occupied_slots)}"
    )

    if occupied_slots:
        print(
            "Slots: "
            + ", ".join(
                sorted(occupied_slots)
            )
        )
    else:
        print(
            "No occupied egg slots."
        )

    # Safety:
    # Always begin with every light OFF.
    all_lights_off()


    for batch in CANDLING_BATCHES:

        print()
        print(
            f"Starting {batch.capitalize()} batch..."
        )

        batch_result = {
            "batch": batch,
            "success": False,
            "crop_count": 0,
            "analysis_count": 0,
            "skipped_count": 0,
            "expected_analysis_count": 0,
            "crops": []
        }

        try:

            # ==========================================
            # TURN CANDLING LIGHTS ON
            # ==========================================

            light_on(batch)

            sleep(
                light_stabilization_seconds
            )


            # ==========================================
            # CAPTURE BATCH IMAGE
            # ==========================================

            capture_result = capture_image(
                batch=batch
            )

            print(
                f"[CAMERA] Captured: "
                f"{capture_result['filename']}"
            )


            # ==========================================
            # CREATE THE 10 SLOT CROPS
            # ==========================================

            crop_result = crop_batch_image(
                capture_result["image_path"],
                batch
            )

            print(
                f"[CROPPER] "
                f"{crop_result['crop_count']} "
                f"{batch.capitalize()} "
                f"slot crops created"
            )


            analyzed_crops = []

            expected_analysis_count = 0


            # ==========================================
            # PROCESS EACH INDIVIDUAL SLOT
            # ==========================================

            for crop in crop_result["crops"]:

                slot_id = crop["slot_id"]


                # --------------------------------------
                # EMPTY SLOT
                # --------------------------------------

                if slot_id not in occupied_slots:

                    crop["analysis_success"] = False
                    crop["analysis_skipped"] = True

                    crop["skip_reason"] = (
                        "Empty egg slot"
                    )

                    print(
                        f"[ML] {slot_id}: "
                        f"SKIPPED - Empty slot"
                    )

                    analyzed_crops.append(
                        crop
                    )

                    continue


                # --------------------------------------
                # OCCUPIED SLOT
                # --------------------------------------

                expected_analysis_count += 1

                print(
                    f"[ML] Analyzing {slot_id}..."
                )


                try:

                    prediction = predict_candling(
                        image_path=
                            crop["image_path"],
                        slot_id=
                            slot_id
                    )


                    prediction_id = (
                        save_ml_prediction(
                            slot_id=
                                slot_id,

                            prediction_type=
                                "candling",

                            prediction=
                                prediction[
                                    "prediction"
                                ],

                            confidence=
                                prediction[
                                    "confidence"
                                ],

                            model_name=
                                prediction[
                                    "model"
                                ],

                            image_path=
                                crop[
                                    "image_path"
                                ]
                        )
                    )


                    # ==================================
                    # APPLY AUTOMATIC CANDLING DECISION
                    # ==================================

                    decision_result = (
                        apply_candling_decision(
                            slot_id=
                                slot_id,

                            prediction=
                                prediction[
                                    "prediction"
                                ],

                            confidence=
                                prediction[
                                    "confidence"
                                ]
                        )
                    )


                    crop[
                        "candling_prediction"
                    ] = prediction[
                        "prediction"
                    ]

                    crop[
                        "candling_confidence"
                    ] = prediction[
                        "confidence"
                    ]

                    crop[
                        "candling_model"
                    ] = prediction[
                        "model"
                    ]

                    crop[
                        "prediction_id"
                    ] = prediction_id

                    crop[
                        "development_status"
                    ] = decision_result[
                        "development_status"
                    ]

                    crop[
                        "removal_flag"
                    ] = decision_result[
                        "removal_flag"
                    ]

                    crop[
                        "decision"
                    ] = decision_result[
                        "decision"
                    ]

                    crop[
                        "analysis_success"
                    ] = True

                    crop[
                        "analysis_skipped"
                    ] = False


                    print(
                        f"     {slot_id}: "
                        f"{prediction['prediction']} "
                        f"("
                        f"{prediction['confidence'] * 100:.2f}"
                        f"%)"
                    )

                    print(
                        f"     Decision: "
                        f"{decision_result['decision']}"
                    )

                    print(
                        f"     Status: "
                        f"{decision_result['development_status']}"
                    )

                    print(
                        f"     Removal Flag: "
                        f"{decision_result['removal_flag']}"
                    )


                except Exception as error:

                    crop[
                        "analysis_success"
                    ] = False

                    crop[
                        "analysis_skipped"
                    ] = False

                    crop[
                        "analysis_error"
                    ] = str(error)

                    print(
                        f"[ML ERROR] "
                        f"{slot_id}: "
                        f"{error}"
                    )


                analyzed_crops.append(
                    crop
                )


            analysis_count = sum(
                1
                for crop in analyzed_crops
                if crop.get(
                    "analysis_success",
                    False
                )
            )


            skipped_count = sum(
                1
                for crop in analyzed_crops
                if crop.get(
                    "analysis_skipped",
                    False
                )
            )


            batch_result = {

                "batch":
                    batch,

                "success":
                    (
                        crop_result[
                            "crop_count"
                        ] == 10

                        and

                        analysis_count
                        == expected_analysis_count
                    ),

                "image_path":
                    capture_result[
                        "image_path"
                    ],

                "filename":
                    capture_result[
                        "filename"
                    ],

                "captured_at":
                    capture_result[
                        "captured_at"
                    ],

                "crop_count":
                    crop_result[
                        "crop_count"
                    ],

                "analysis_count":
                    analysis_count,

                "skipped_count":
                    skipped_count,

                "expected_analysis_count":
                    expected_analysis_count,

                "crops":
                    analyzed_crops
            }


        except Exception as error:

            print(
                f"[ERROR] "
                f"{batch.capitalize()} "
                f"batch failed: "
                f"{error}"
            )

            batch_result = {

                "batch":
                    batch,

                "success":
                    False,

                "error":
                    str(error),

                "crop_count":
                    0,

                "analysis_count":
                    0,

                "skipped_count":
                    0,

                "expected_analysis_count":
                    0,

                "crops":
                    []
            }


        finally:

            try:

                light_off(
                    batch
                )

            except Exception as light_error:

                print(
                    f"[WARNING] "
                    f"Could not turn off "
                    f"{batch} lights: "
                    f"{light_error}"
                )


        results.append(
            batch_result
        )


    # ==============================================
    # FINAL SAFETY SHUTDOWN
    # ==============================================

    all_lights_off()


    finished_at = datetime.now()


    successful_batches = sum(
        1
        for result in results
        if result.get(
            "success",
            False
        )
    )


    total_crops = sum(
        result.get(
            "crop_count",
            0
        )
        for result in results
    )


    total_analyses = sum(
        result.get(
            "analysis_count",
            0
        )
        for result in results
    )


    total_skipped = sum(
        result.get(
            "skipped_count",
            0
        )
        for result in results
    )


    expected_analyses = len(
        occupied_slots
    )


    print()
    print("=================================")
    print(" Candling Sequence Complete")
    print("=================================")


    print(
        f"Started        : "
        f"{started_at.isoformat(timespec='seconds')}"
    )

    print(
        f"Finished       : "
        f"{finished_at.isoformat(timespec='seconds')}"
    )

    print(
        f"Batch Captures : "
        f"{successful_batches} / 3"
    )

    print(
        f"Egg Crops      : "
        f"{total_crops} / 30"
    )

    print(
        f"Occupied Eggs  : "
        f"{expected_analyses}"
    )

    print(
        f"ML Analyses    : "
        f"{total_analyses} / "
        f"{expected_analyses}"
    )

    print(
        f"Empty Skipped  : "
        f"{total_skipped}"
    )


    return {

        "success":
            (
                successful_batches == 3

                and total_crops == 30

                and total_analyses
                    == expected_analyses
            ),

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

        "occupied_eggs":
            expected_analyses,

        "total_analyses":
            total_analyses,

        "total_skipped":
            total_skipped,

        "captures":
            results
    }


if __name__ == "__main__":

    run_candling_sequence()