#include "heater_controller.h"
#include <math.h>

namespace SmartHatch {

// SHT45 operating measurement range.
static const float SENSOR_MIN_TEMPERATURE_C = -40.0f;
static const float SENSOR_MAX_TEMPERATURE_C = 125.0f;


// ==========================================================
// CONFIGURATION VALIDATION
// ==========================================================

bool isHeaterConfigValid(const HeaterConfig& config) {

    // Reject NaN and infinite configuration values.
    if (
        !isfinite(config.targetTemperatureC) ||
        !isfinite(config.hysteresisC) ||
        !isfinite(config.maximumTemperatureC)
    ) {
        return false;
    }

    // Target must remain within the sensor range.
    if (
        config.targetTemperatureC < SENSOR_MIN_TEMPERATURE_C ||
        config.targetTemperatureC > SENSOR_MAX_TEMPERATURE_C
    ) {
        return false;
    }

    // Hysteresis cannot be negative.
    if (config.hysteresisC < 0.0f) {
        return false;
    }

    // Negative maximum temperature is invalid.
    // Zero means the additional cutoff is disabled.
    if (config.maximumTemperatureC < 0.0f) {
        return false;
    }

    const float lowerThreshold =
        getLowerThreshold(config);

    const float upperThreshold =
        getUpperThreshold(config);

    // Verify calculated thresholds.
    if (
        !isfinite(lowerThreshold) ||
        !isfinite(upperThreshold)
    ) {
        return false;
    }

    if (
        lowerThreshold < SENSOR_MIN_TEMPERATURE_C ||
        upperThreshold > SENSOR_MAX_TEMPERATURE_C
    ) {
        return false;
    }

    // If a maximum cutoff is configured,
    // it must be above the heating OFF threshold.
    if (config.maximumTemperatureC > 0.0f) {

        if (
            config.maximumTemperatureC > SENSOR_MAX_TEMPERATURE_C ||
            config.maximumTemperatureC <= upperThreshold
        ) {
            return false;
        }
    }

    return true;
}


// ==========================================================
// TEMPERATURE THRESHOLDS
// ==========================================================

float getLowerThreshold(const HeaterConfig& config) {

    return config.targetTemperatureC -
           (config.hysteresisC / 2.0f);
}


float getUpperThreshold(const HeaterConfig& config) {

    return config.targetTemperatureC +
           (config.hysteresisC / 2.0f);
}


// ==========================================================
// HEATER CONTROL EVALUATION
// ==========================================================

HeaterResult evaluateHeater(
    const HeaterConfig& config,
    const HeaterInput& input
) {

    HeaterResult result;

    // Default condition is always OFF.
    result.commandOn = false;

    result.status = HeaterStatus::SensorUnavailable;


    // ------------------------------------------------------
    // 1. SIMULATION SAFETY
    // ------------------------------------------------------

    if (!config.simulationEnabled) {

        result.status = HeaterStatus::SimulationDisabled;

        return result;
    }


    // ------------------------------------------------------
    // 2. OPERATING MODE
    // ------------------------------------------------------

    if (!config.automaticMode && !input.manualMode) {

        result.status = HeaterStatus::Disabled;

        return result;
    }


    // ------------------------------------------------------
    // 3. CONFIGURATION VALIDATION
    // ------------------------------------------------------

    if (!isHeaterConfigValid(config)) {

        result.status = HeaterStatus::ConfigurationInvalid;

        return result;
    }


    // ------------------------------------------------------
    // 4. SENSOR VALIDATION
    // ------------------------------------------------------

    if (
        !input.sensorValid ||
        !isfinite(input.temperatureC) ||
        input.temperatureC < SENSOR_MIN_TEMPERATURE_C ||
        input.temperatureC > SENSOR_MAX_TEMPERATURE_C
    ) {

        result.status = HeaterStatus::SensorUnavailable;

        return result;
    }


    // ------------------------------------------------------
    // 5. MAXIMUM TEMPERATURE PROTECTION
    // ------------------------------------------------------

    if (
        config.maximumTemperatureC > 0.0f &&
        input.temperatureC >= config.maximumTemperatureC
    ) {

        result.commandOn = false;

        result.status = HeaterStatus::Overtemperature;

        return result;
    }


    // ------------------------------------------------------
    // 6. MANUAL SIMULATION CONTROL
    // ------------------------------------------------------

    // Manual ON enables the same thermostat; OFF overrides it.
    if (input.manualMode && !input.manualCommandOn) {
        result.status = HeaterStatus::ManualSimulation;
        return result;
    }


    // ------------------------------------------------------
    // 7. AUTOMATIC HYSTERESIS CONTROL
    // ------------------------------------------------------

    const float lowerThreshold =
        getLowerThreshold(config);

    const float upperThreshold =
        getUpperThreshold(config);


    // Temperature at or below lower threshold:
    // Request heating ON.

    if (input.temperatureC <= lowerThreshold) {

        result.commandOn = true;
    }


    // Temperature at or above upper threshold:
    // Request heating OFF.

    else if (input.temperatureC >= upperThreshold) {

        result.commandOn = false;
    }


    // Temperature inside hysteresis band:
    // Preserve previous command.

    else {

        result.commandOn = input.previousCommandOn;
    }


    result.status = input.manualMode ? HeaterStatus::ManualSimulation
                                     : HeaterStatus::AutomaticSimulation;

    return result;
}


// ==========================================================
// STATUS NAME
// ==========================================================

const char* getStatusName(HeaterStatus status) {

    switch (status) {

        case HeaterStatus::Initializing:
            return "initializing";

        case HeaterStatus::Disabled:
            return "disabled";

        case HeaterStatus::SimulationDisabled:
            return "simulation_disabled";

        case HeaterStatus::ConfigurationInvalid:
            return "configuration_invalid";

        case HeaterStatus::SensorUnavailable:
            return "sensor_unavailable";

        case HeaterStatus::Overtemperature:
            return "overtemperature";

        case HeaterStatus::AutomaticSimulation:
            return "automatic_simulation";

        case HeaterStatus::ManualSimulation:
            return "manual_simulation";

        default:
            return "unknown";
    }
}

}
