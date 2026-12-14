#ifndef SMARTHATCH_HEATER_CONTROLLER_H
#define SMARTHATCH_HEATER_CONTROLLER_H

namespace SmartHatch {

enum class HeaterStatus {
    Initializing,
    Disabled,
    ConfigurationInvalid,
    SensorUnavailable,
    Overtemperature,
    AutomaticControl,
    ManualControl
};

struct HeaterConfig {
    float targetTemperatureC;
    float hysteresisC;
    float maximumTemperatureC;
    bool automaticMode;
};

struct HeaterInput {
    float temperatureC;
    bool sensorValid;
    bool previousCommandOn;

    // Manual mode uses the selected thermostat target. The manual
    // command enables thermostat regulation; it never bypasses limits.
    // This flag must be false when the manual command lease is invalid.
    bool manualMode;
    bool manualCommandOn;
};

struct HeaterResult {
    bool commandOn;
    HeaterStatus status;
};

// Configuration validation.
bool isHeaterConfigValid(const HeaterConfig& config);

// Temperature thresholds.
float getLowerThreshold(const HeaterConfig& config);
float getUpperThreshold(const HeaterConfig& config);

// Local thermostat evaluation. This function is independent of Wi-Fi,
// telemetry, simulation mode, and the physical output driver.
HeaterResult evaluateHeater(
    const HeaterConfig& config,
    const HeaterInput& input
);

// Status description.
const char* getStatusName(HeaterStatus status);

}

#endif
