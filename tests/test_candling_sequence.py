"""
SmartHatch simulated end-to-end candling regression test.

Uses a temporary database, image, and crop directories.
Does not access the real egg database or physical hardware.
"""

import sqlite3
import tempfile

from importlib import import_module
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import scripts.init_database as setup
import egg_management.manager as manager
import ml.prediction_store as store
import candling.decision as decision
import candling.sequence as sequence
import camera.capture as camera
import image_processing.cropper as cropper
import incubation.schedule as schedule


dashboard = import_module("dashboard.app")


def main():
    print("=== SmartHatch Candling Regression Test ===")

    with tempfile.TemporaryDirectory(
        prefix="smarthatch_candling_test_"
    ) as folder:

        root = Path(folder)
        db = root / "test.db"
        camera_dir = root / "camera"
        crop_dir = root / "crops"
        image_path = root / "test_image.jpg"

        camera_dir.mkdir()
        crop_dir.mkdir()

        Image.new(
            "RGB",
            (1000, 400),
            (100, 100, 100)
        ).save(image_path)

        with (
            patch.object(setup, "DB_PATH", db),
            patch.object(manager, "DB_PATH", db),
            patch.object(store, "DB_PATH", db),
            patch.object(decision, "DB_PATH", db),
            patch.object(sequence, "DB_PATH", db),
            patch.object(schedule, "DB_PATH", db),
            patch.object(dashboard, "DB_PATH", db),
            patch.object(camera, "CAMERA_DIR", camera_dir),
            patch.object(cropper, "CROP_DIR", crop_dir),
            patch.object(
                camera,
                "get_latest_uploaded_image",
                return_value=image_path
            )
        ):
            setup.initialize_database()

            for slot in ("C01", "C03", "D05", "G04"):
                manager.insert_egg(slot)

            result = sequence.run_candling_sequence(
                light_stabilization_seconds=0
            )

            assert result["success"]
            assert result["successful_batches"] == 3
            assert result["total_crops"] == 30
            assert result["occupied_eggs"] == 4
            assert result["total_analyses"] == 4
            assert result["total_skipped"] == 26

            print("PASS: Candling sequence and slot counts")

            with sqlite3.connect(db) as conn:
                saved = conn.execute(
                    "SELECT COUNT(*) FROM ml_predictions"
                ).fetchone()[0]

                mock_count = conn.execute(
                    "SELECT COUNT(*) FROM ml_predictions "
                    "WHERE model_name = 'mock_candling'"
                ).fetchone()[0]

            assert saved == 4
            assert mock_count == 4

            print("PASS: Four simulated predictions stored")

            expected = {
                "C01": ("Developing", 0),
                "C03": ("Infertile", 1),
                "D05": ("Needs Review", 0),
                "G04": ("Possible Non-Viable", 1),
            }

            for slot, (status, flag) in expected.items():
                egg = manager.get_slot(slot)

                assert egg["development_status"] == status
                assert egg["removal_flag"] == flag

            print("PASS: Candling decisions and flags")

            response = dashboard.app.test_client().get("/")
            assert response.status_code == 200

            eggs = {
                egg["slot_id"]: egg
                for egg in dashboard.get_eggs()
            }

            assert sum(
                egg["removal_flag"]
                for egg in eggs.values()
            ) == 2

            assert eggs["C03"]["ml_candling_status"] == "infertile"
            assert (
                eggs["G04"]["ml_candling_status"]
                == "possible_nonviable"
            )

            print("PASS: Dashboard integration")

    print("\nALL CANDLING REGRESSION CHECKS PASSED")
    print("Real database was not modified.")


if __name__ == "__main__":
    main()
