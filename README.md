# SmartHatchML

A Raspberry Pi 5-based smart chicken egg incubator
with machine learning-assisted candling analysis.

## Project Scope

- Chicken eggs only, without breed restrictions.
- Fixed incubation capacity of 30 chicken eggs.
- Temperature and humidity monitoring.
- Independent temperature regulation through XH-W3001.
- Egg image acquisition using a USB webcam.
- MobileNetV2-based candling image classification.
- Classification categories:
  - Visible Embryonic Development
  - No Visible Embryonic Development
- Manual review for unclear or low-confidence results.
- Automated incubation-day tracking.
- Independent incubation batch management.
- Fixed LED candling board beneath the egg tray.
- Local web-based monitoring dashboard.

## Main Hardware

- Raspberry Pi 5
- SHT45 temperature and humidity sensor
- XH-W3001 temperature controller
- USB webcam
- 12V SMD 2835 LED strip
- 3.3V-compatible MOSFET switching module
- Dedicated 12V DC power supply

## Software Architecture

- Python
- MobileNetV2
- TensorFlow Lite / LiteRT deployment
- OpenCV
- SQLite
- Local web dashboard

## Development Status

Project reconstruction in progress.

The Raspberry Pi software, hardware interfaces,
machine learning pipeline, database, and dashboard
will be developed and tested as independent modules.
