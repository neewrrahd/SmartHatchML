#include <Arduino.h>
#include <unity.h>
#include <math.h>

#include "heater_controller.h"
#include "command_lease.h"
#include "candling_interlock.h"
#include "candling_interlock_protocol.h"

using namespace SmartHatch;


// ==========================================================
// DEFAULT TEST CONFIGURATION
// ==========================================================

static HeaterConfig config = {
    37.50f,
    0.50f,
    39.00f,
    true
};


// ==========================================================
// TEST HELPERS
// ==========================================================

static HeaterResult evaluateWithConfig(
    const HeaterConfig& testConfig,
    float temperature,
    bool previousCommand = false,
    bool sensorValid = true
) {

    HeaterInput input = {
        temperature,
        sensorValid,
        previousCommand,
        false,
        false
    };

    return evaluateHeater(testConfig, input);
}


static HeaterResult evaluate(
    float temperature,
    bool previousCommand = false,
    bool sensorValid = true
) {

    return evaluateWithConfig(
        config,
        temperature,
        previousCommand,
        sensorValid
    );
}


static HeaterResult evaluateManual(
    float temperature,
    bool manualCommandOn,
    bool sensorValid = true
) {

    HeaterConfig manualConfig = config;
    manualConfig.automaticMode = false;

    HeaterInput input = {
        temperature,
        sensorValid,
        false,
        true,
        manualCommandOn
    };

    return evaluateHeater(manualConfig, input);
}


// ==========================================================
// 1. BASIC TEMPERATURE CONTROL
// ==========================================================

void test_cold_temperature_turns_heater_on() {

    HeaterResult result = evaluate(31.00f);

    TEST_ASSERT_TRUE(result.commandOn);
}


void test_automatic_thermostat_does_not_depend_on_network_state() {
    // The thermostat module has no Wi-Fi or server dependency. A valid local
    // sensor sample must produce the same automatic demand on its own.
    HeaterResult result = evaluate(37.20f, false, true);
    TEST_ASSERT_TRUE(result.commandOn);
    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::AutomaticControl),
        static_cast<int>(result.status)
    );
}


void test_temperature_below_lower_threshold() {

    HeaterResult result = evaluate(37.24f);

    TEST_ASSERT_TRUE(result.commandOn);
}


void test_exact_lower_threshold_turns_heater_on() {

    HeaterResult result = evaluate(37.25f);

    TEST_ASSERT_TRUE(result.commandOn);
}


void test_temperature_above_lower_threshold_retains_off() {

    HeaterResult result = evaluate(37.26f, false);

    TEST_ASSERT_FALSE(result.commandOn);
}


void test_temperature_inside_band_retains_on_state() {

    HeaterResult result = evaluate(37.50f, true);

    TEST_ASSERT_TRUE(result.commandOn);
}


void test_temperature_inside_band_retains_off_state() {

    HeaterResult result = evaluate(37.50f, false);

    TEST_ASSERT_FALSE(result.commandOn);
}


void test_temperature_below_upper_threshold_retains_on() {

    HeaterResult result = evaluate(37.74f, true);

    TEST_ASSERT_TRUE(result.commandOn);
}


void test_upper_threshold_turns_heater_off() {

    HeaterResult result = evaluate(37.75f, true);

    TEST_ASSERT_FALSE(result.commandOn);
}


// ==========================================================
// 2. MAXIMUM TEMPERATURE PROTECTION
// ==========================================================

void test_39_degree_cutoff() {

    HeaterResult result = evaluate(39.00f, true);

    TEST_ASSERT_FALSE(result.commandOn);

    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::Overtemperature),
        static_cast<int>(result.status)
    );
}


void test_temperature_just_below_cutoff_is_not_overtemperature() {
    HeaterResult result = evaluate(38.99f, true);

    TEST_ASSERT_FALSE(result.commandOn);

    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::AutomaticControl),
        static_cast<int>(result.status)
    );
}


void test_temperature_above_cutoff() {

    HeaterResult result = evaluate(39.01f, true);

    TEST_ASSERT_FALSE(result.commandOn);

    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::Overtemperature),
        static_cast<int>(result.status)
    );
}


// ==========================================================
// 3. SENSOR VALIDATION
// ==========================================================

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


void test_infinite_temperature_forces_heater_off() {

    HeaterResult result = evaluate(INFINITY, true, true);

    TEST_ASSERT_FALSE(result.commandOn);

    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::SensorUnavailable),
        static_cast<int>(result.status)
    );
}


void test_temperature_below_sensor_range_is_rejected() {

    HeaterResult result = evaluate(-40.01f, true, true);

    TEST_ASSERT_FALSE(result.commandOn);

    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::SensorUnavailable),
        static_cast<int>(result.status)
    );
}


void test_temperature_above_sensor_range_is_rejected() {

    HeaterResult result = evaluate(125.01f, true, true);

    TEST_ASSERT_FALSE(result.commandOn);

    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::SensorUnavailable),
        static_cast<int>(result.status)
    );
}


// ==========================================================
// 4. OPERATING MODE TESTS
// ==========================================================

void test_disabled_automatic_mode() {

    HeaterConfig disabledConfig = config;

    disabledConfig.automaticMode = false;

    HeaterInput input = {
        31.00f,
        true,
        true,
        false,
        false
    };

    HeaterResult result = evaluateHeater(
        disabledConfig,
        input
    );

    TEST_ASSERT_FALSE(result.commandOn);

    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::Disabled),
        static_cast<int>(result.status)
    );
}




// ==========================================================
// 5. MANUAL MODE TESTS
// ==========================================================

void test_manual_mode_requests_heater_on() {

    HeaterResult result = evaluateManual(37.25f, true);

    TEST_ASSERT_TRUE(result.commandOn);
    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::ManualControl),
        static_cast<int>(result.status)
    );
}


void test_manual_mode_requests_heater_off() {

    HeaterResult result = evaluateManual(31.00f, false);

    TEST_ASSERT_FALSE(result.commandOn);
    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::ManualControl),
        static_cast<int>(result.status)
    );
}


void test_manual_on_is_still_blocked_by_overtemperature() {

    HeaterResult result = evaluateManual(39.00f, true);

    TEST_ASSERT_FALSE(result.commandOn);
    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::Overtemperature),
        static_cast<int>(result.status)
    );
}


void test_manual_on_is_blocked_when_sensor_is_invalid() {

    HeaterResult result = evaluateManual(31.00f, true, false);

    TEST_ASSERT_FALSE(result.commandOn);
    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::SensorUnavailable),
        static_cast<int>(result.status)
    );
}


void test_manual_on_obeys_thermostat_upper_threshold() {

    // Manual enable does not bypass the thermostat.
    HeaterResult result = evaluateManual(37.90f, true);

    TEST_ASSERT_FALSE(result.commandOn);
    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::ManualControl),
        static_cast<int>(result.status)
    );
}




void test_manual_control_status_name() {

    TEST_ASSERT_EQUAL_STRING(
        "manual_control",
        getStatusName(HeaterStatus::ManualControl)
    );
}


// ==========================================================
// 6. CONFIGURATION VALIDATION
// ==========================================================

void test_valid_configuration_is_accepted() {

    TEST_ASSERT_TRUE(isHeaterConfigValid(config));
}


void test_nan_target_temperature_is_rejected() {

    HeaterConfig invalidConfig = config;

    invalidConfig.targetTemperatureC = NAN;

    TEST_ASSERT_FALSE(
        isHeaterConfigValid(invalidConfig)
    );
}


void test_infinite_hysteresis_is_rejected() {

    HeaterConfig invalidConfig = config;

    invalidConfig.hysteresisC = INFINITY;

    TEST_ASSERT_FALSE(
        isHeaterConfigValid(invalidConfig)
    );
}


void test_negative_hysteresis_is_rejected() {

    HeaterConfig invalidConfig = config;

    invalidConfig.hysteresisC = -0.50f;

    TEST_ASSERT_FALSE(
        isHeaterConfigValid(invalidConfig)
    );
}


void test_negative_maximum_temperature_is_rejected() {

    HeaterConfig invalidConfig = config;

    invalidConfig.maximumTemperatureC = -1.0f;

    TEST_ASSERT_FALSE(
        isHeaterConfigValid(invalidConfig)
    );
}


void test_cutoff_equal_to_upper_threshold_is_rejected() {

    HeaterConfig invalidConfig = config;

    invalidConfig.maximumTemperatureC = 37.75f;

    TEST_ASSERT_FALSE(
        isHeaterConfigValid(invalidConfig)
    );
}


void test_cutoff_below_upper_threshold_is_rejected() {

    HeaterConfig invalidConfig = config;

    invalidConfig.maximumTemperatureC = 37.70f;

    TEST_ASSERT_FALSE(
        isHeaterConfigValid(invalidConfig)
    );
}


void test_cutoff_above_sensor_range_is_rejected() {

    HeaterConfig invalidConfig = config;

    invalidConfig.maximumTemperatureC = 130.0f;

    TEST_ASSERT_FALSE(
        isHeaterConfigValid(invalidConfig)
    );
}


void test_upper_threshold_outside_sensor_range_is_rejected() {

    HeaterConfig invalidConfig = config;

    invalidConfig.targetTemperatureC = 124.90f;

    invalidConfig.hysteresisC = 0.50f;

    TEST_ASSERT_FALSE(
        isHeaterConfigValid(invalidConfig)
    );
}


void test_lower_threshold_outside_sensor_range_is_rejected() {

    HeaterConfig invalidConfig = config;

    invalidConfig.targetTemperatureC = -39.90f;

    invalidConfig.hysteresisC = 0.50f;

    TEST_ASSERT_FALSE(
        isHeaterConfigValid(invalidConfig)
    );
}


void test_invalid_configuration_forces_heater_off() {

    HeaterConfig invalidConfig = config;

    invalidConfig.targetTemperatureC = NAN;

    HeaterResult result = evaluateWithConfig(
        invalidConfig,
        31.00f,
        true
    );

    TEST_ASSERT_FALSE(result.commandOn);

    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::ConfigurationInvalid),
        static_cast<int>(result.status)
    );
}


// ==========================================================
// 7. STATUS VALIDATION
// ==========================================================

void test_configuration_invalid_status_name() {

    TEST_ASSERT_EQUAL_STRING(
        "configuration_invalid",
        getStatusName(HeaterStatus::ConfigurationInvalid)
    );
}


// ==========================================================
// 8. TEMPERATURE RECOVERY
// ==========================================================

void test_control_returns_to_automatic_after_temperature_falls() {

    HeaterResult result = evaluate(37.00f, false);

    TEST_ASSERT_TRUE(result.commandOn);

    TEST_ASSERT_EQUAL_INT(
        static_cast<int>(HeaterStatus::AutomaticControl),
        static_cast<int>(result.status)
    );
}


// ==========================================================
// 9. THRESHOLD CALCULATIONS
// ==========================================================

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



// ==========================================================
// 10. MANUAL COMMAND LEASE INVALIDATION
// ==========================================================

static const uint32_t TEST_MANUAL_LEASE_MS = 15000UL;

void test_manual_on_is_rejected_after_startup_until_safe_command() {
    ManualCommandLease lease;

    TEST_ASSERT_TRUE(lease.isInvalidated());
    TEST_ASSERT_FALSE(
        lease.acceptCommand(true, true, 100U, TEST_MANUAL_LEASE_MS)
    );
    TEST_ASSERT_TRUE(lease.isInvalidated());
    TEST_ASSERT_FALSE(lease.isValid(100U, TEST_MANUAL_LEASE_MS));
}

void test_manual_off_rearms_invalidated_lease() {
    ManualCommandLease lease;

    lease.invalidate();

    TEST_ASSERT_TRUE(
        lease.acceptCommand(true, false, 200U, TEST_MANUAL_LEASE_MS)
    );
    TEST_ASSERT_FALSE(lease.isInvalidated());
    TEST_ASSERT_TRUE(lease.isValid(200U, TEST_MANUAL_LEASE_MS));
}

void test_manual_on_is_accepted_after_explicit_off_rearm() {
    ManualCommandLease lease;

    TEST_ASSERT_TRUE(
        lease.acceptCommand(true, false, 100U, TEST_MANUAL_LEASE_MS)
    );
    TEST_ASSERT_TRUE(
        lease.acceptCommand(true, true, 200U, TEST_MANUAL_LEASE_MS)
    );
    TEST_ASSERT_TRUE(lease.isValid(200U, TEST_MANUAL_LEASE_MS));
}

void test_wifi_loss_invalidates_manual_on_lease() {
    ManualCommandLease lease;

    TEST_ASSERT_TRUE(
        lease.acceptCommand(true, false, 100U, TEST_MANUAL_LEASE_MS)
    );
    TEST_ASSERT_TRUE(
        lease.acceptCommand(true, true, 200U, TEST_MANUAL_LEASE_MS)
    );

    lease.invalidate();

    TEST_ASSERT_TRUE(lease.isInvalidated());
    TEST_ASSERT_FALSE(lease.isValid(300U, TEST_MANUAL_LEASE_MS));
    TEST_ASSERT_FALSE(
        lease.acceptCommand(true, true, 400U, TEST_MANUAL_LEASE_MS)
    );
}

void test_expired_lease_rejects_replayed_manual_on() {
    ManualCommandLease lease;

    TEST_ASSERT_TRUE(
        lease.acceptCommand(true, false, 100U, TEST_MANUAL_LEASE_MS)
    );
    TEST_ASSERT_TRUE(
        lease.acceptCommand(true, true, 200U, TEST_MANUAL_LEASE_MS)
    );

    TEST_ASSERT_FALSE(
        lease.isValid(15201U, TEST_MANUAL_LEASE_MS)
    );
    TEST_ASSERT_TRUE(lease.isInvalidated());

    TEST_ASSERT_FALSE(
        lease.acceptCommand(true, true, 15202U, TEST_MANUAL_LEASE_MS)
    );
}

void test_active_poll_renews_lease_before_expiration() {
    ManualCommandLease lease;

    TEST_ASSERT_TRUE(
        lease.acceptCommand(true, false, 100U, TEST_MANUAL_LEASE_MS)
    );
    TEST_ASSERT_TRUE(
        lease.acceptCommand(true, true, 200U, TEST_MANUAL_LEASE_MS)
    );
    TEST_ASSERT_TRUE(
        lease.acceptCommand(true, true, 10000U, TEST_MANUAL_LEASE_MS)
    );

    TEST_ASSERT_TRUE(
        lease.isValid(24999U, TEST_MANUAL_LEASE_MS)
    );
}

void test_automatic_command_can_rearm_invalidated_lease() {
    ManualCommandLease lease;

    lease.invalidate();

    TEST_ASSERT_TRUE(
        lease.acceptCommand(false, false, 500U, TEST_MANUAL_LEASE_MS)
    );
    TEST_ASSERT_FALSE(lease.isInvalidated());
    TEST_ASSERT_TRUE(lease.isValid(500U, TEST_MANUAL_LEASE_MS));
}

void test_manual_off_can_rearm_after_wifi_loss() {
    ManualCommandLease lease;

    TEST_ASSERT_TRUE(
        lease.acceptCommand(true, false, 100U, TEST_MANUAL_LEASE_MS)
    );
    TEST_ASSERT_TRUE(
        lease.acceptCommand(true, true, 200U, TEST_MANUAL_LEASE_MS)
    );

    lease.invalidate();

    TEST_ASSERT_TRUE(
        lease.acceptCommand(true, false, 300U, TEST_MANUAL_LEASE_MS)
    );
    TEST_ASSERT_TRUE(lease.isValid(300U, TEST_MANUAL_LEASE_MS));
}

// ==========================================================
// UNITY TEST RUNNER
// ==========================================================

void test_manual_custom_target_and_39_cutoff() {
    HeaterConfig manual = {38.0f, 0.5f, 39.0f, false};
    HeaterInput input = {37.75f, true, false, true, true};
    TEST_ASSERT_TRUE(evaluateHeater(manual, input).commandOn);
    input.temperatureC = 38.0f;
    input.previousCommandOn = true;
    TEST_ASSERT_TRUE(evaluateHeater(manual, input).commandOn);
    input.previousCommandOn = false;
    TEST_ASSERT_FALSE(evaluateHeater(manual, input).commandOn);
    input.temperatureC = 38.25f;
    input.previousCommandOn = true;
    TEST_ASSERT_FALSE(evaluateHeater(manual, input).commandOn);
    input.temperatureC = 39.0f;
    auto result = evaluateHeater(manual, input);
    TEST_ASSERT_FALSE(result.commandOn);
    TEST_ASSERT_EQUAL_INT(static_cast<int>(HeaterStatus::Overtemperature), static_cast<int>(result.status));
    input.temperatureC = 31.0f;
    input.manualCommandOn = false;
    TEST_ASSERT_FALSE(evaluateHeater(manual, input).commandOn);
    input.manualMode = false; // expired lease (automaticMode is false)
    input.manualCommandOn = true;
    TEST_ASSERT_FALSE(evaluateHeater(manual, input).commandOn);
}


// ==========================================================
// CANDLING HEATER INTERLOCK - PROTOCOL V2
// ==========================================================

void test_startup_gate_inhibits_until_server_synchronization() {
    CandlingInterlock interlock;
    bool changed = false;

    TEST_ASSERT_FALSE(interlock.isSynchronized());
    TEST_ASSERT_TRUE(interlock.isActive());
    TEST_ASSERT_FALSE(interlock.hasRequest());

    TEST_ASSERT_TRUE(interlock.applyCommand(
        "0123456789abcdef0123456789abcdef",
        1U,
        false,
        &changed
    ));

    TEST_ASSERT_TRUE(changed);
    TEST_ASSERT_TRUE(interlock.isSynchronized());
    TEST_ASSERT_FALSE(interlock.isServerAcknowledged());
    TEST_ASSERT_TRUE(interlock.isActive());
    TEST_ASSERT_FALSE(interlock.requestedInhibit());
    TEST_ASSERT_EQUAL_UINT32(1U, interlock.revision());

    // The startup output gate opens only after the Pi records the ACK.
    interlock.setServerAcknowledged(true);
    TEST_ASSERT_TRUE(interlock.isServerAcknowledged());
    TEST_ASSERT_FALSE(interlock.isActive());
}

void test_server_acknowledgement_is_required_to_open_output_gate() {
    CandlingInterlock interlock;
    bool changed = false;

    TEST_ASSERT_TRUE(interlock.applyCommand(
        "22222222222222222222222222222222",
        11U,
        false,
        &changed
    ));

    TEST_ASSERT_TRUE(interlock.isSynchronized());
    TEST_ASSERT_TRUE(interlock.isActive());

    interlock.setServerAcknowledged(false);
    TEST_ASSERT_TRUE(interlock.isActive());

    interlock.setServerAcknowledged(true);
    TEST_ASSERT_FALSE(interlock.isActive());
}


void test_active_candling_inhibit_remains_latched_without_timeout() {
    CandlingInterlock interlock;
    bool changed = false;

    TEST_ASSERT_TRUE(interlock.applyCommand(
        "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        2U,
        true,
        &changed
    ));

    TEST_ASSERT_TRUE(changed);
    TEST_ASSERT_TRUE(interlock.isSynchronized());
    TEST_ASSERT_TRUE(interlock.isActive());
    TEST_ASSERT_TRUE(interlock.requestedInhibit());

    // There is deliberately no millis-based expiry in protocol v2.
    TEST_ASSERT_TRUE(interlock.isActive());
    TEST_ASSERT_TRUE(interlock.requestedInhibit());
}

void test_repeated_identical_revision_is_idempotent() {
    CandlingInterlock interlock;
    bool changed = false;

    TEST_ASSERT_TRUE(interlock.applyCommand(
        "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
        3U,
        true,
        &changed
    ));
    TEST_ASSERT_TRUE(changed);

    TEST_ASSERT_TRUE(interlock.applyCommand(
        "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
        3U,
        true,
        &changed
    ));
    TEST_ASSERT_FALSE(changed);
    TEST_ASSERT_TRUE(interlock.isActive());
}

void test_matching_newer_revision_explicitly_releases_inhibit() {
    CandlingInterlock interlock;
    bool changed = false;

    TEST_ASSERT_TRUE(interlock.applyCommand(
        "cccccccccccccccccccccccccccccccc",
        4U,
        true,
        &changed
    ));
    TEST_ASSERT_TRUE(interlock.isActive());

    TEST_ASSERT_TRUE(interlock.applyCommand(
        "cccccccccccccccccccccccccccccccc",
        5U,
        false,
        &changed
    ));

    TEST_ASSERT_TRUE(changed);
    TEST_ASSERT_TRUE(interlock.isActive());
    TEST_ASSERT_FALSE(interlock.requestedInhibit());
    TEST_ASSERT_EQUAL_UINT32(5U, interlock.revision());

    // A release revision does not resume the thermostat until the Pi has
    // acknowledged that exact revision.
    interlock.setServerAcknowledged(true);
    TEST_ASSERT_FALSE(interlock.isActive());
}

void test_stale_or_mismatched_release_cannot_clear_active_inhibit() {
    CandlingInterlock interlock;
    bool changed = false;

    TEST_ASSERT_TRUE(interlock.applyCommand(
        "dddddddddddddddddddddddddddddddd",
        6U,
        true,
        &changed
    ));

    TEST_ASSERT_FALSE(interlock.applyCommand(
        "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
        7U,
        false,
        &changed
    ));

    TEST_ASSERT_TRUE(interlock.isActive());
    TEST_ASSERT_TRUE(interlock.requestedInhibit());
    TEST_ASSERT_EQUAL_UINT32(6U, interlock.revision());
    TEST_ASSERT_EQUAL_STRING(
        "dddddddddddddddddddddddddddddddd",
        interlock.requestId()
    );
}

void test_older_revision_is_rejected() {
    CandlingInterlock interlock;
    bool changed = false;

    TEST_ASSERT_TRUE(interlock.applyCommand(
        "ffffffffffffffffffffffffffffffff",
        9U,
        true,
        &changed
    ));

    TEST_ASSERT_FALSE(interlock.applyCommand(
        "11111111111111111111111111111111",
        8U,
        false,
        &changed
    ));

    TEST_ASSERT_TRUE(interlock.isActive());
    TEST_ASSERT_EQUAL_UINT32(9U, interlock.revision());
}

void test_same_revision_conflicting_state_is_rejected() {
    CandlingInterlock interlock;
    bool changed = false;

    TEST_ASSERT_TRUE(interlock.applyCommand(
        "1234567890abcdef1234567890abcdef",
        10U,
        true,
        &changed
    ));

    TEST_ASSERT_FALSE(interlock.applyCommand(
        "1234567890abcdef1234567890abcdef",
        10U,
        false,
        &changed
    ));

    TEST_ASSERT_TRUE(interlock.isActive());
}

void test_same_revision_conflict_fails_closed_from_inactive_state() {
    CandlingInterlock interlock;
    bool changed = false;

    TEST_ASSERT_TRUE(interlock.applyCommand(
        "33333333333333333333333333333333",
        12U,
        false,
        &changed
    ));
    interlock.setServerAcknowledged(true);
    TEST_ASSERT_FALSE(interlock.isActive());

    TEST_ASSERT_FALSE(interlock.applyCommand(
        "33333333333333333333333333333333",
        12U,
        true,
        &changed
    ));

    TEST_ASSERT_TRUE(interlock.isActive());
    TEST_ASSERT_TRUE(interlock.requestedInhibit()); // Fault latches active.
}


void test_interlock_rejects_invalid_request_ids_and_zero_revision() {
    CandlingInterlock interlock;
    bool changed = false;

    TEST_ASSERT_FALSE(interlock.applyCommand("", 1U, true, &changed));
    TEST_ASSERT_FALSE(interlock.applyCommand(
        "not-a-uuid",
        1U,
        true,
        &changed
    ));
    TEST_ASSERT_FALSE(interlock.applyCommand(
        "0123456789abcdef0123456789abcdef",
        0U,
        true,
        &changed
    ));

    TEST_ASSERT_FALSE(interlock.isSynchronized());
    TEST_ASSERT_TRUE(interlock.isActive());
}

static SmartHatch::CandlingInterlockResponseFields makeValidInterlockResponseFields() {
    SmartHatch::CandlingInterlockResponseFields fields = {};
    fields.present = true;

    fields.protocolVersionValid = true;
    fields.protocolVersion = 2U;

    fields.requestIdValid = true;
    fields.requestId = "0123456789abcdef0123456789abcdef";

    fields.revisionValid = true;
    fields.revision = 17U;

    fields.inhibitValid = true;
    fields.inhibit = false;

    fields.acknowledgedValid = true;
    fields.acknowledged = false;

    return fields;
}

void test_interlock_response_requires_complete_desired_state() {
    SmartHatch::ValidatedCandlingInterlockState validated = {};
    SmartHatch::CandlingInterlockResponseFields fields =
        makeValidInterlockResponseFields();

    fields.present = false;
    TEST_ASSERT_FALSE(SmartHatch::validateCandlingInterlockResponse(
        fields, "SMARTHATCH_ESP32_001", 2U, &validated
    ));

    fields = makeValidInterlockResponseFields();
    fields.protocolVersionValid = false;
    TEST_ASSERT_FALSE(SmartHatch::validateCandlingInterlockResponse(
        fields, "SMARTHATCH_ESP32_001", 2U, &validated
    ));

    fields = makeValidInterlockResponseFields();
    fields.requestIdValid = false;
    TEST_ASSERT_FALSE(SmartHatch::validateCandlingInterlockResponse(
        fields, "SMARTHATCH_ESP32_001", 2U, &validated
    ));

    fields = makeValidInterlockResponseFields();
    fields.revisionValid = false;
    TEST_ASSERT_FALSE(SmartHatch::validateCandlingInterlockResponse(
        fields, "SMARTHATCH_ESP32_001", 2U, &validated
    ));

    fields = makeValidInterlockResponseFields();
    fields.inhibitValid = false;
    TEST_ASSERT_FALSE(SmartHatch::validateCandlingInterlockResponse(
        fields, "SMARTHATCH_ESP32_001", 2U, &validated
    ));
}

void test_interlock_response_rejects_wrong_protocol_invalid_id_and_zero_revision() {
    SmartHatch::ValidatedCandlingInterlockState validated = {};
    SmartHatch::CandlingInterlockResponseFields fields =
        makeValidInterlockResponseFields();

    fields.protocolVersion = 1U;
    TEST_ASSERT_FALSE(SmartHatch::validateCandlingInterlockResponse(
        fields, "SMARTHATCH_ESP32_001", 2U, &validated
    ));

    fields = makeValidInterlockResponseFields();
    fields.requestId = "0123456789ABCDEF0123456789ABCDEF";
    TEST_ASSERT_FALSE(SmartHatch::validateCandlingInterlockResponse(
        fields, "SMARTHATCH_ESP32_001", 2U, &validated
    ));

    fields = makeValidInterlockResponseFields();
    fields.revision = 0U;
    TEST_ASSERT_FALSE(SmartHatch::validateCandlingInterlockResponse(
        fields, "SMARTHATCH_ESP32_001", 2U, &validated
    ));
}

void test_interlock_acknowledgement_requires_exact_matching_fields() {
    SmartHatch::ValidatedCandlingInterlockState validated = {};
    SmartHatch::CandlingInterlockResponseFields fields =
        makeValidInterlockResponseFields();

    fields.acknowledged = true;
    fields.acknowledgedRequestIdValid = true;
    fields.acknowledgedRequestId = fields.requestId;
    fields.acknowledgedRevisionValid = true;
    fields.acknowledgedRevision = fields.revision;
    fields.acknowledgedInhibitValid = true;
    fields.acknowledgedInhibit = fields.inhibit;
    fields.acknowledgedDeviceIdValid = true;
    fields.acknowledgedDeviceId = "SMARTHATCH_ESP32_001";

    TEST_ASSERT_TRUE(SmartHatch::validateCandlingInterlockResponse(
        fields, "SMARTHATCH_ESP32_001", 2U, &validated
    ));
    TEST_ASSERT_TRUE(validated.acknowledgementMatches);

    fields.acknowledgedRevision = fields.revision - 1U;
    TEST_ASSERT_TRUE(SmartHatch::validateCandlingInterlockResponse(
        fields, "SMARTHATCH_ESP32_001", 2U, &validated
    ));
    TEST_ASSERT_FALSE(validated.acknowledgementMatches);

    fields.acknowledgedRevision = fields.revision;
    fields.acknowledgedRequestId = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
    TEST_ASSERT_TRUE(SmartHatch::validateCandlingInterlockResponse(
        fields, "SMARTHATCH_ESP32_001", 2U, &validated
    ));
    TEST_ASSERT_FALSE(validated.acknowledgementMatches);

    fields.acknowledgedRequestId = fields.requestId;
    fields.acknowledgedInhibit = true;
    TEST_ASSERT_TRUE(SmartHatch::validateCandlingInterlockResponse(
        fields, "SMARTHATCH_ESP32_001", 2U, &validated
    ));
    TEST_ASSERT_FALSE(validated.acknowledgementMatches);

    fields.acknowledgedInhibit = fields.inhibit;
    fields.acknowledgedDeviceId = "OTHER_DEVICE";
    TEST_ASSERT_TRUE(SmartHatch::validateCandlingInterlockResponse(
        fields, "SMARTHATCH_ESP32_001", 2U, &validated
    ));
    TEST_ASSERT_FALSE(validated.acknowledgementMatches);
}

void test_interlock_acknowledgement_rejects_missing_or_wrongly_typed_fields() {
    SmartHatch::ValidatedCandlingInterlockState validated = {};
    SmartHatch::CandlingInterlockResponseFields fields =
        makeValidInterlockResponseFields();

    fields.acknowledged = true;
    fields.acknowledgedRequestIdValid = true;
    fields.acknowledgedRequestId = fields.requestId;
    fields.acknowledgedRevisionValid = true;
    fields.acknowledgedRevision = fields.revision;
    fields.acknowledgedInhibitValid = true;
    fields.acknowledgedInhibit = fields.inhibit;
    fields.acknowledgedDeviceIdValid = true;
    fields.acknowledgedDeviceId = "SMARTHATCH_ESP32_001";

    fields.acknowledgedInhibitValid = false;
    TEST_ASSERT_TRUE(SmartHatch::validateCandlingInterlockResponse(
        fields, "SMARTHATCH_ESP32_001", 2U, &validated
    ));
    TEST_ASSERT_FALSE(validated.acknowledgementMatches);

    fields.acknowledgedInhibitValid = true;
    fields.acknowledgedRevisionValid = false;
    TEST_ASSERT_TRUE(SmartHatch::validateCandlingInterlockResponse(
        fields, "SMARTHATCH_ESP32_001", 2U, &validated
    ));
    TEST_ASSERT_FALSE(validated.acknowledgementMatches);

    fields.acknowledgedRevisionValid = true;
    fields.acknowledgedRequestIdValid = false;
    TEST_ASSERT_TRUE(SmartHatch::validateCandlingInterlockResponse(
        fields, "SMARTHATCH_ESP32_001", 2U, &validated
    ));
    TEST_ASSERT_FALSE(validated.acknowledgementMatches);
}

void test_unacknowledged_interlock_state_does_not_require_null_ack_metadata() {
    SmartHatch::ValidatedCandlingInterlockState validated = {};
    SmartHatch::CandlingInterlockResponseFields fields =
        makeValidInterlockResponseFields();

    fields.acknowledged = false;
    fields.acknowledgedRequestIdValid = false;
    fields.acknowledgedRevisionValid = false;
    fields.acknowledgedInhibitValid = false;
    fields.acknowledgedDeviceIdValid = false;

    TEST_ASSERT_TRUE(SmartHatch::validateCandlingInterlockResponse(
        fields, "SMARTHATCH_ESP32_001", 2U, &validated
    ));
    TEST_ASSERT_FALSE(validated.acknowledgementMatches);
    TEST_ASSERT_EQUAL_UINT32(17U, validated.revision);
}

void test_invalidating_interlock_authorization_closes_gate_and_preserves_revision() {
    CandlingInterlock interlock;
    bool changed = false;

    TEST_ASSERT_TRUE(interlock.applyCommand(
        "44444444444444444444444444444444",
        21U,
        false,
        &changed
    ));
    interlock.setServerAcknowledged(true);
    TEST_ASSERT_FALSE(interlock.isActive());

    interlock.invalidateAuthorization();

    TEST_ASSERT_TRUE(interlock.isSynchronized());
    TEST_ASSERT_TRUE(interlock.hasRequest());
    TEST_ASSERT_FALSE(interlock.isServerAcknowledged());
    TEST_ASSERT_TRUE(interlock.isActive());
    TEST_ASSERT_EQUAL_UINT32(21U, interlock.revision());
    TEST_ASSERT_EQUAL_STRING(
        "44444444444444444444444444444444",
        interlock.requestId()
    );

    // A stale response cannot restore authorization after invalidation.
    TEST_ASSERT_FALSE(interlock.applyCommand(
        "44444444444444444444444444444444",
        20U,
        false,
        &changed
    ));
    TEST_ASSERT_TRUE(interlock.isActive());
    TEST_ASSERT_FALSE(interlock.isServerAcknowledged());
}


void setup() {

    delay(2000);

    UNITY_BEGIN();


    // BASIC TEMPERATURE CONTROL

    RUN_TEST(test_cold_temperature_turns_heater_on);
    RUN_TEST(test_automatic_thermostat_does_not_depend_on_network_state);
    RUN_TEST(test_temperature_below_lower_threshold);
    RUN_TEST(test_exact_lower_threshold_turns_heater_on);
    RUN_TEST(test_temperature_above_lower_threshold_retains_off);
    RUN_TEST(test_temperature_inside_band_retains_on_state);
    RUN_TEST(test_temperature_inside_band_retains_off_state);
    RUN_TEST(test_temperature_below_upper_threshold_retains_on);
    RUN_TEST(test_upper_threshold_turns_heater_off);


    // MAXIMUM TEMPERATURE

    RUN_TEST(test_39_degree_cutoff);
    RUN_TEST(test_temperature_just_below_cutoff_is_not_overtemperature);
    RUN_TEST(test_temperature_above_cutoff);


    // SENSOR VALIDATION

    RUN_TEST(test_invalid_sensor_forces_heater_off);
    RUN_TEST(test_nan_temperature_forces_heater_off);
    RUN_TEST(test_infinite_temperature_forces_heater_off);
    RUN_TEST(test_temperature_below_sensor_range_is_rejected);
    RUN_TEST(test_temperature_above_sensor_range_is_rejected);


    // OPERATING MODES

    RUN_TEST(test_disabled_automatic_mode);


    // MANUAL MODE

    RUN_TEST(test_manual_mode_requests_heater_on);
    RUN_TEST(test_manual_mode_requests_heater_off);
    RUN_TEST(test_manual_on_is_still_blocked_by_overtemperature);
    RUN_TEST(test_manual_on_is_blocked_when_sensor_is_invalid);
    RUN_TEST(test_manual_on_obeys_thermostat_upper_threshold);
    RUN_TEST(test_manual_custom_target_and_39_cutoff);
    RUN_TEST(test_manual_control_status_name);


    // CONFIGURATION VALIDATION

    RUN_TEST(test_valid_configuration_is_accepted);
    RUN_TEST(test_nan_target_temperature_is_rejected);
    RUN_TEST(test_infinite_hysteresis_is_rejected);
    RUN_TEST(test_negative_hysteresis_is_rejected);
    RUN_TEST(test_negative_maximum_temperature_is_rejected);
    RUN_TEST(test_cutoff_equal_to_upper_threshold_is_rejected);
    RUN_TEST(test_cutoff_below_upper_threshold_is_rejected);
    RUN_TEST(test_cutoff_above_sensor_range_is_rejected);
    RUN_TEST(test_upper_threshold_outside_sensor_range_is_rejected);
    RUN_TEST(test_lower_threshold_outside_sensor_range_is_rejected);
    RUN_TEST(test_invalid_configuration_forces_heater_off);


    // STATUS VALIDATION

    RUN_TEST(test_configuration_invalid_status_name);


    // RECOVERY

    RUN_TEST(test_control_returns_to_automatic_after_temperature_falls);


    // THRESHOLD CALCULATIONS

    RUN_TEST(test_lower_threshold_calculation);
    RUN_TEST(test_upper_threshold_calculation);


    // CANDLING HEATER INTERLOCK - PROTOCOL V2

    RUN_TEST(test_startup_gate_inhibits_until_server_synchronization);
    RUN_TEST(test_server_acknowledgement_is_required_to_open_output_gate);
    RUN_TEST(test_active_candling_inhibit_remains_latched_without_timeout);
    RUN_TEST(test_repeated_identical_revision_is_idempotent);
    RUN_TEST(test_matching_newer_revision_explicitly_releases_inhibit);
    RUN_TEST(test_stale_or_mismatched_release_cannot_clear_active_inhibit);
    RUN_TEST(test_older_revision_is_rejected);
    RUN_TEST(test_same_revision_conflicting_state_is_rejected);
    RUN_TEST(test_same_revision_conflict_fails_closed_from_inactive_state);
    RUN_TEST(test_interlock_rejects_invalid_request_ids_and_zero_revision);
    RUN_TEST(test_interlock_response_requires_complete_desired_state);
    RUN_TEST(test_interlock_response_rejects_wrong_protocol_invalid_id_and_zero_revision);
    RUN_TEST(test_interlock_acknowledgement_requires_exact_matching_fields);
    RUN_TEST(test_interlock_acknowledgement_rejects_missing_or_wrongly_typed_fields);
    RUN_TEST(test_unacknowledged_interlock_state_does_not_require_null_ack_metadata);
    RUN_TEST(test_invalidating_interlock_authorization_closes_gate_and_preserves_revision);


    // MANUAL COMMAND LEASE INVALIDATION

    RUN_TEST(test_manual_on_is_rejected_after_startup_until_safe_command);
    RUN_TEST(test_manual_off_rearms_invalidated_lease);
    RUN_TEST(test_manual_on_is_accepted_after_explicit_off_rearm);
    RUN_TEST(test_wifi_loss_invalidates_manual_on_lease);
    RUN_TEST(test_expired_lease_rejects_replayed_manual_on);
    RUN_TEST(test_active_poll_renews_lease_before_expiration);
    RUN_TEST(test_automatic_command_can_rearm_invalidated_lease);
    RUN_TEST(test_manual_off_can_rearm_after_wifi_loss);


    UNITY_END();
}


void loop() {

    delay(1000);
}
