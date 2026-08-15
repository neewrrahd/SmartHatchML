"""
SmartHatch ML Inference Module

Current behavior:
    - Checks whether a trained egg-type model exists.
    - Uses mock predictions until real model loading is implemented.

Future behavior:
    - Load the trained MobileNetV2 model.
    - Preprocess uploaded images.
    - Perform real Chicken / Duck / Goose classification.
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
    "egg_type_model.tflite",
    "egg_type_model.keras",
    "egg_type_model.h5"
]


def find_model_file():
    """
    Search the models folder for a supported
    SmartHatch egg-type model.

    Returns:
        Path:
            If a supported model file is found.

        None:
            If no supported model file exists.
    """

    for filename in SUPPORTED_MODEL_FILES:

        model_path = MODEL_DIR / filename

        if model_path.exists():
            return model_path

    return None


def get_model_status():
    """
    Get information about the currently available
    egg-type machine-learning model.

    Returns:
        Dictionary containing model status.
    """

    model_path = find_model_file()

    if model_path is None:

        return {
            "available": False,
            "mode": "mock",
            "model_name": "mock",
            "model_path": None
        }

    return {
        "available": True,
        "mode": "model_available",
        "model_name": model_path.name,
        "model_path": str(model_path)
    }


def predict_egg_type(image_path):
    """
    Predict the egg type from an image.

    Currently:
        Uses a mock prediction.

    Later:
        This function will load the actual trained
        MobileNetV2 model and perform real inference.

    Args:
        image_path:
            Path to the egg image.

    Returns:
        Dictionary containing:
            prediction
            confidence
            model
            image_path
            real_model_available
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

    model_status = get_model_status()

    # ==================================================
    # TEMPORARY MOCK INFERENCE
    #
    # This will later be replaced with actual
    # MobileNetV2 / TensorFlow Lite inference.
    # ==================================================

    result = {
        "prediction": "chicken",
        "confidence": 0.94,
        "model": "mock",
        "image_path": str(image),
        "real_model_available": model_status["available"]
    }

    return result


if __name__ == "__main__":

    print("SmartHatch ML Inference Module")
    print("-----------------------------")

    status = get_model_status()

    if status["available"]:

        print("Model File : FOUND")
        print(f"Model Name : {status['model_name']}")
        print(f"Model Path : {status['model_path']}")
        print("Inference  : Mock mode for now")

    else:

        print("Model File : NOT FOUND")
        print("Model      : Mock")
        print("Inference  : Mock mode")

    print("-----------------------------")
    print("Waiting for image input...")