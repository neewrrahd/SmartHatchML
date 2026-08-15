"""
SmartHatch Candling ML Inference Module

Current mode:
    Mock candling classification.

Future mode:
    Real trained candling model.

Planned classes:
    developing
    infertile
    possible_nonviable
    unclear
"""

from pathlib import Path


PROJECT_DIR = Path.home() / "SmartHatchML"
MODEL_DIR = PROJECT_DIR / "models"

VALID_IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".webp"
}

SUPPORTED_MODEL_FILES = [
    "candling_model.tflite",
    "candling_model.keras",
    "candling_model.h5"
]

VALID_CLASSES = {
    "developing",
    "infertile",
    "possible_nonviable",
    "unclear"
}


def find_candling_model():
    """
    Look for a trained candling model.
    """

    for filename in SUPPORTED_MODEL_FILES:

        model_path = MODEL_DIR / filename

        if model_path.exists():
            return model_path

    return None


def get_candling_model_status():
    """
    Return current candling model status.
    """

    model_path = find_candling_model()

    if model_path is None:

        return {
            "available": False,
            "mode": "mock",
            "model_name": "mock_candling",
            "model_path": None
        }

    return {
        "available": True,
        "mode": "model_available",
        "model_name": model_path.name,
        "model_path": str(model_path)
    }


def predict_candling(image_path, slot_id=None):
    """
    Analyze one cropped egg image.

    Current implementation:
        Returns a deterministic mock result.

    Later:
        Loads the real trained candling model.

    Args:
        image_path:
            Path to individual egg crop.

        slot_id:
            Egg slot such as C01, D04, or G10.

    Returns:
        Dictionary containing prediction information.
    """

    if not image_path:
        raise ValueError(
            "No image path was provided."
        )

    image = Path(image_path)

    if not image.exists():
        raise FileNotFoundError(
            f"Image not found: {image}"
        )

    if image.suffix.lower() not in VALID_IMAGE_EXTENSIONS:
        raise ValueError(
            f"Unsupported image format: {image.suffix}"
        )

    model_status = get_candling_model_status()

    # ==================================================
    # TEMPORARY MOCK CANDLING CLASSIFICATION
    #
    # Uses the slot number so results remain predictable
    # during software testing.
    # ==================================================

    slot_number = 1

    if slot_id:

        try:
            slot_number = int(
                str(slot_id)[1:]
            )

        except (ValueError, IndexError):
            slot_number = 1

    mock_results = [
        {
            "prediction": "developing",
            "confidence": 0.93
        },
        {
            "prediction": "developing",
            "confidence": 0.89
        },
        {
            "prediction": "infertile",
            "confidence": 0.88
        },
        {
            "prediction": "possible_nonviable",
            "confidence": 0.86
        },
        {
            "prediction": "unclear",
            "confidence": 0.72
        }
    ]

    mock_result = mock_results[
        (slot_number - 1) % len(mock_results)
    ]

    return {
        "slot_id": slot_id,
        "prediction": mock_result["prediction"],
        "confidence": mock_result["confidence"],
        "model": "mock_candling",
        "image_path": str(image),
        "real_model_available":
            model_status["available"]
    }


if __name__ == "__main__":

    print("SmartHatch Candling ML")
    print("----------------------")

    status = get_candling_model_status()

    if status["available"]:

        print("Model File : FOUND")
        print(
            f"Model Name : "
            f"{status['model_name']}"
        )

        print(
            "Inference  : Mock mode for now"
        )

    else:

        print("Model File : NOT FOUND")
        print("Model      : Mock Candling")
        print("Inference  : Mock mode")

    print("----------------------")
    print("Waiting for egg crop input...")