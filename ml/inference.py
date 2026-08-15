"""
SmartHatch ML Inference Module

Current mode:
    Mock prediction

Future mode:
    MobileNetV2 egg-type classification
"""

from pathlib import Path


VALID_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def predict_egg_type(image_path):
    """
    Predict the egg type from an image.

    Currently uses a mock prediction.
    The trained MobileNetV2 model will replace the mock section later.

    Args:
        image_path: Path to the egg image.

    Returns:
        Dictionary containing prediction information.
    """

    if not image_path:
        raise ValueError("No image path was provided.")

    image = Path(image_path)

    if not image.exists():
        raise FileNotFoundError(f"Image not found: {image}")

    if image.suffix.lower() not in VALID_IMAGE_EXTENSIONS:
        raise ValueError(
            f"Unsupported image format: {image.suffix}"
        )

    # --------------------------------------------------
    # MOCK ML PREDICTION
    # Replace this section later with MobileNetV2.
    # --------------------------------------------------

    result = {
        "prediction": "chicken",
        "confidence": 0.94,
        "model": "mock",
        "image_path": str(image)
    }

    return result


if __name__ == "__main__":
    print("SmartHatch ML Inference Module")
    print("-----------------------------")
    print("Status: Ready")
    print("Model : Mock")
    print("Waiting for image input...")