
#ifndef SMARTHATCH_HEATER_CONTROLLER_H
#define SMARTHATCH_HEATER_CONTROLLER_H

namespace SmartHatch {

enum class HeaterStatus {
    Initializing,
    Disabled,
    SimulationDisabled,
    SensorUnavailable,
    Overtemperature,
    AutomaticSimulation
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
};

struct HeaterResult {
    bool commandOn;
    HeaterStatus status;
};

float getLowerThreshold(const HeaterConfig& config);

float getUpperThreshold(const HeaterConfig& config);

HeaterResult evaluateHeater(
    const HeaterConfig& config,
    const HeaterInput& input
);

const char* getStatusName(HeaterStatus status);

}

#endif
