# SmartHatchML

A Raspberry Pi 5-based smart chicken egg incubator with machine-learning-assisted egg detection and candling classification.

## Project Scope

- Chicken eggs only, without breed restrictions.
- Fixed incubation capacity of 30 chicken eggs per tray.
- Temperature and humidity monitoring.
- ESP32-based heater control (relay integration pending).
- Candling image upload through the local dashboard.
- YOLOv8n-based egg detection.
- MobileNetV2-based candling image classification.
- Two classification categories: Fertile and Infertile.
- Manual review for uncertain or low-confidence predictions.
- Manual association of detected eggs with their physical tray positions.
- Automated incubation-day tracking.
- Independent incubation batch management.
- Planned 12V SMD 2835 LED candling strip beneath the egg tray.
- Local web-based monitoring dashboard.

## Candling Classification

### Current Classification Model

The currently integrated MobileNetV2 model uses two classification categories:

| Class | Description |
|---|---|
| Fertile | Model predicts the egg belongs to the fertile class. |
| Infertile | Model predicts the egg belongs to the infertile class. |

These are the original fertility classification labels used by the existing model.

**Current classification scope:** The integrated MobileNetV2 model uses Fertile and Infertile as its two classification categories. These are the only candling classification categories currently supported by SmartHatchML.


### Manual Review System

Manual Review is a verification workflow, not a third machine learning classification category.

The system flags predictions for manual review when:

- Model confidence is below the configured threshold.
- Classification or confidence output is missing or invalid.
- An inference error occurs.

The default confidence threshold is 80%, configurable through the `CANDLING_CONFIDENCE_THRESHOLD` environment variable.

During manual verification:

1. The original ML classification is retained.
2. The original confidence score is preserved.
3. The reviewer independently selects Fertile or Infertile.
4. The reviewed classification and reviewer notes are stored separately.
5. The review status is updated after successful verification.

The system does not automatically remove eggs based on ML predictions. Any decision concerning egg removal remains under human supervision.

## Machine Learning Pipeline

The current candling inference pipeline consists of:

1. **YOLOv8n (ONNX)** – Detects individual eggs within the uploaded candling image.
2. **MobileNetV2 (TensorFlow Lite)** – Classifies detected egg images into Fertile or Infertile.
3. **Confidence Evaluation** – Determines whether a prediction requires manual review.
4. **Manual Verification** – Allows the user to review uncertain predictions and record a human-verified classification.

The existing inference pipeline is reused by the Flask backend. Candling session creation does not retrain the machine learning models.

## Target Hardware

- Raspberry Pi 5
- SHT45 temperature and humidity sensor
- ESP32 heater-control interface (relay integration pending)
- Camera
- 12V SMD 2835 LED strip
- 3.3V-compatible MOSFET switching module
- Dedicated 12V DC power supply

## Software Architecture

- Python
- Flask
- SQLAlchemy
- SQLite
- YOLOv8n ONNX
- MobileNetV2 TensorFlow Lite
- OpenCV
- HTML, CSS, and JavaScript
- Local web-based dashboard

## Main System Features

### Incubation Management
- Create and manage incubation batches.
- Register individual eggs.
- Track egg positions within the 30-egg tray.
- Automatically calculate incubation days from the recorded start date.
- Maintain individual egg statuses.

### Candling Management
- Upload candling images.
- Detect eggs using YOLOv8n.
- Classify detected eggs using MobileNetV2.
- Display detection and classification confidence.
- View annotated images and individual egg crops.
- Associate detections with physical tray positions.
- Maintain candling session history.

### Manual Review
- Retrieve predictions requiring verification.
- Review individual egg images.
- Record human-verified classifications.
- Store reviewer notes.
- Preserve original ML predictions and confidence scores.

### Monitoring Dashboard
- Monitor incubation batches.
- Access candling sessions.
- Review egg detection and classification results.
- Access system health information.

## Current Development Status

The project has completed its initial backend reconstruction and candling frontend integration.

Implemented software components include:

- Flask application and API architecture.
- Incubation batch and egg management.
- Candling session management.
- YOLOv8n and MobileNetV2 pipeline integration.
- Manual egg association.
- Manual classification review.
- Database persistence.
- Candling dashboard integration.

### Latest Verified Development Milestone

**Git commit:** `5fa46b5`

**Commit message:** `feat: integrate candling frontend and manual review workflow`

**Automated validation:**
- 34 automated tests passed.
- 7 Flask smoke tests passed.
- JavaScript syntax validation passed.
- Python compilation passed.

### Remaining Development Work

- Real-world candling image integration testing.
- Visual verification of the complete dashboard workflow.
- Physical camera integration.
- SHT45 sensor integration.
- LED candling hardware integration.
- Further machine learning dataset evaluation and model improvement.

The project remains under active development, with software integration, hardware implementation, and machine learning validation progressing as separate but connected development components.
