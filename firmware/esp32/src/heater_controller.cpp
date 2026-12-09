#include "heater_controller.h"
#include <math.h>

namespace SmartHatch {

float getLowerThreshold(const HeaterConfig& config) {
    return config.targetTemperatureC -
           (config.hysteresisC / 2.0f);
}

float getUpperThreshold(const HeaterConfig& config) {
    return config.targetTemperatureC +
           (config.hysteresisC / 2.0f);
}

HeaterResult evaluateHeater(
    const HeaterConfig& config,
    const HeaterInput& input
) {
    HeaterResult result;

    result.commandOn = false;
    result.status = HeaterStatus::SensorUnavailable;

    if (!config.simulationEnabled) {
        result.status = HeaterStatus::SimulationDisabled;
        return result;
    }

    if (!config.automaticMode) {
        result.status = HeaterStatus::Disabled;
        return result;
    }

    if (!input.sensorValid || !isfinite(input.temperatureC)) {
        result.status = HeaterStatus::SensorUnavailable;
        return result;
    }

    if (
        config.maximumTemperatureC > 0.0f &&
        input.temperatureC >= config.maximumTemperatureC
    ) {
        result.status = HeaterStatus::Overtemperature;
        return result;
    }

    const float lowerThreshold = getLowerThreshold(config);
    const float upperThreshold = getUpperThreshold(config);

    if (input.temperatureC <= lowerThreshold) {
        result.commandOn = true;
    }
    else if (input.temperatureC >= upperThreshold) {
        result.commandOn = false;
    }
    else {
        result.commandOn = input.previousCommandOn;
    }

    result.status = HeaterStatus::AutomaticSimulation;

    return result;
}

const char* getStatusName(HeaterStatus status) {
    switch (status) {

        case HeaterStatus::Initializing:
            return "initializing";

        case HeaterStatus::Disabled:
            return "disabled";

        case HeaterStatus::SimulationDisabled:
            return "simulation_disabled";

        case HeaterStatus::SensorUnavailable:
            return "sensor_unavailable";

        case HeaterStatus::Overtemperature:
            return "overtemperature";

        case HeaterStatus::AutomaticSimulation:
            return "automatic_simulation";

        default:
            return "unknown";
    }
}

}
