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
    if (
        !isfinite(config.targetTemperatureC) ||
        !isfinite(config.hysteresisC) ||
        !isfinite(config.maximumTemperatureC)
    ) {
        return false;
    }

    if (
        config.targetTemperatureC < SENSOR_MIN_TEMPERATURE_C ||
        config.targetTemperatureC > SENSOR_MAX_TEMPERATURE_C
    ) {
        return false;
    }

    if (config.hysteresisC < 0.0f) {
        return false;
    }

    // Zero disables this additional software cutoff. A negative value is invalid.
    if (config.maximumTemperatureC < 0.0f) {
        return false;
    }

    const float lowerThreshold = getLowerThreshold(config);
    const float upperThreshold = getUpperThreshold(config);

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

    // If a maximum cutoff is configured, it must be above the normal
    // thermostat OFF threshold or the controller would be self-conflicting.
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
    return config.targetTemperatureC - (config.hysteresisC / 2.0f);
}

float getUpperThreshold(const HeaterConfig& config) {
    return config.targetTemperatureC + (config.hysteresisC / 2.0f);
}

// ==========================================================
// HEATER CONTROL EVALUATION
// ==========================================================

HeaterResult evaluateHeater(
    const HeaterConfig& config,
    const HeaterInput& input
) {
    HeaterResult result;
    result.commandOn = false;
    result.status = HeaterStatus::SensorUnavailable;

    // 1. Operating mode / manual lease.
    // A disabled manual lease must fail OFF. Automatic mode is local and
    // does not require a server command or Wi-Fi connection.
    if (!config.automaticMode && !input.manualMode) {
        result.status = HeaterStatus::Disabled;
        return result;
    }

    // 2. Configuration validation.
    if (!isHeaterConfigValid(config)) {
        result.status = HeaterStatus::ConfigurationInvalid;
        return result;
    }

    // 3. Sensor validation.
    if (
        !input.sensorValid ||
        !isfinite(input.temperatureC) ||
        input.temperatureC < SENSOR_MIN_TEMPERATURE_C ||
        input.temperatureC > SENSOR_MAX_TEMPERATURE_C
    ) {
        result.status = HeaterStatus::SensorUnavailable;
        return result;
    }

    // 4. Provisional software overtemperature cutoff.
    // This is not a substitute for independent physical thermal protection.
    if (
        config.maximumTemperatureC > 0.0f &&
        input.temperatureC >= config.maximumTemperatureC
    ) {
        result.commandOn = false;
        result.status = HeaterStatus::Overtemperature;
        return result;
    }

    // 5. Manual OFF overrides thermostat demand. Manual ON merely enables
    // the same thermostat regulation used by Automatic mode.
    if (input.manualMode && !input.manualCommandOn) {
        result.status = HeaterStatus::ManualControl;
        return result;
    }

    // 6. Hysteresis thermostat.
    const float lowerThreshold = getLowerThreshold(config);
    const float upperThreshold = getUpperThreshold(config);

    if (input.temperatureC <= lowerThreshold) {
        result.commandOn = true;
    } else if (input.temperatureC >= upperThreshold) {
        result.commandOn = false;
    } else {
        // Preserve the previous demand while inside the hysteresis band.
        result.commandOn = input.previousCommandOn;
    }

    result.status = input.manualMode
        ? HeaterStatus::ManualControl
        : HeaterStatus::AutomaticControl;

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
        case HeaterStatus::ConfigurationInvalid:
            return "configuration_invalid";
        case HeaterStatus::SensorUnavailable:
            return "sensor_unavailable";
        case HeaterStatus::Overtemperature:
            return "overtemperature";
        case HeaterStatus::AutomaticControl:
            return "automatic_control";
        case HeaterStatus::ManualControl:
            return "manual_control";
        default:
            return "unknown";
    }
}

}
