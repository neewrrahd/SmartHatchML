#ifndef SMARTHATCH_HEATER_CONTROLLER_H
#define SMARTHATCH_HEATER_CONTROLLER_H

namespace SmartHatch {

enum class HeaterStatus {
    Initializing,
    Disabled,
    SimulationDisabled,
    ConfigurationInvalid,
    SensorUnavailable,
    Overtemperature,
    AutomaticSimulation,
    ManualSimulation
};

struct HeaterConfig {
    float targetTemperatureC;
    float hysteresisC;
    float maximumTemperatureC;

    bool simulationEnabled;
    bool automaticMode;
};

struct HeaterInput {
    float temperatureC;
    bool sensorValid;
    bool previousCommandOn;

    // Manual mode uses the selected thermostat target. The manual
    // command enables regulation, never bypasses temperature limits.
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

// Main heater control evaluation.
HeaterResult evaluateHeater(
    const HeaterConfig& config,
    const HeaterInput& input
);

// Status description.
const char* getStatusName(HeaterStatus status);

}

#endif
