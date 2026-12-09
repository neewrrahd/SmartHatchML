#include <Arduino.h>
#include <unity.h>
#include <math.h>

#include "heater_controller.h"

using namespace SmartHatch;

static HeaterConfig config = {
    37.50f,
    0.50f,
    38.00f,
    true,
    true
};

static HeaterResult evaluate(
    float temperature,
    bool previousCommand = false,
    bool sensorValid = true
) {
    HeaterInput input = {
        temperature,
        sensorValid,
        previousCommand
    };

    return evaluateHeater(config, input);
}

// BASIC TEMPERATURE TESTS

void test_cold_temperature_turns_heater_on() {
    HeaterResult result = evaluate(31.00f);
    TEST_ASSERT_TRUE(result.commandOn);
}

void test_temperature_below_lower_threshold() {
    HeaterResult result = evaluate(37.24f);
    TEST_ASSERT_TRUE(result.commandOn);
}

void test_temperature_inside_band_retains_on_state() {
    HeaterResult result = evaluate(37.50f, true);
    TEST_ASSERT_TRUE(result.commandOn);
}

void test_temperature_inside_band_retains_off_state() {
    HeaterResult result = evaluate(37.50f, false);
    TEST_ASSERT_FALSE(result.commandOn);
}

void test_upper_threshold_turns_heater_off() {
    HeaterResult result = evaluate(37.75f, true);
    TEST_ASSERT_FALSE(result.commandOn);
}

// MAXIMUM TEMPERATURE TESTS

void test_38_degree_cutoff() {
    HeaterResult result = evaluate(38.00f, true);

    TEST_ASSERT_FALSE(result.commandOn);

    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::Overtemperature),
        static_cast<int>(result.status)
    );
}

void test_temperature_above_cutoff() {
    HeaterResult result = evaluate(38.50f, true);

    TEST_ASSERT_FALSE(result.commandOn);

    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::Overtemperature),
        static_cast<int>(result.status)
    );
}

// SENSOR VALIDATION TESTS

void test_invalid_sensor_forces_heater_off() {
    HeaterResult result = evaluate(31.00f, true, false);

    TEST_ASSERT_FALSE(result.commandOn);

    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::SensorUnavailable),
        static_cast<int>(result.status)
    );
}

void test_nan_temperature_forces_heater_off() {
    HeaterResult result = evaluate(NAN, true, true);

    TEST_ASSERT_FALSE(result.commandOn);

    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::SensorUnavailable),
        static_cast<int>(result.status)
    );
}

// OPERATING MODE TESTS

void test_disabled_automatic_mode() {
    HeaterConfig disabledConfig = config;
    disabledConfig.automaticMode = false;

    HeaterInput input = {31.00f, true, true};

    HeaterResult result = evaluateHeater(disabledConfig, input);

    TEST_ASSERT_FALSE(result.commandOn);

    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::Disabled),
        static_cast<int>(result.status)
    );
}

void test_simulation_disabled() {
    HeaterConfig disabledConfig = config;
    disabledConfig.simulationEnabled = false;

    HeaterInput input = {31.00f, true, false};

    HeaterResult result = evaluateHeater(disabledConfig, input);

    TEST_ASSERT_FALSE(result.commandOn);

    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::SimulationDisabled),
        static_cast<int>(result.status)
    );
}

// RECOVERY TEST

void test_heater_can_recover_after_overtemperature() {
    HeaterResult result = evaluate(37.00f, false);

    TEST_ASSERT_TRUE(result.commandOn);

    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::AutomaticSimulation),
        static_cast<int>(result.status)
    );
}

// THRESHOLD TESTS

void test_lower_threshold_calculation() {
    TEST_ASSERT_FLOAT_WITHIN(
        0.001f,
        37.25f,
        getLowerThreshold(config)
    );
}

void test_upper_threshold_calculation() {
    TEST_ASSERT_FLOAT_WITHIN(
        0.001f,
        37.75f,
        getUpperThreshold(config)
    );
}

// UNITY TEST RUNNER

void setup() {
    delay(2000);

    UNITY_BEGIN();

    RUN_TEST(test_cold_temperature_turns_heater_on);
    RUN_TEST(test_temperature_below_lower_threshold);
    RUN_TEST(test_temperature_inside_band_retains_on_state);
    RUN_TEST(test_temperature_inside_band_retains_off_state);
    RUN_TEST(test_upper_threshold_turns_heater_off);

    RUN_TEST(test_38_degree_cutoff);
    RUN_TEST(test_temperature_above_cutoff);

    RUN_TEST(test_invalid_sensor_forces_heater_off);
    RUN_TEST(test_nan_temperature_forces_heater_off);

    RUN_TEST(test_disabled_automatic_mode);
    RUN_TEST(test_simulation_disabled);

    RUN_TEST(test_heater_can_recover_after_overtemperature);

    RUN_TEST(test_lower_threshold_calculation);
    RUN_TEST(test_upper_threshold_calculation);

    UNITY_END();
}

void loop() {
    delay(1000);
}
