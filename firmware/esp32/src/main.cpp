#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <WiFiClient.h>
#include <HTTPClient.h>
#include <Adafruit_SHT4x.h>
#include <math.h>
#include <cstring>
#include <ArduinoJson.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include <freertos/task.h>
#include "heater_controller.h"
#include "command_lease.h"
#include "candling_interlock.h"
#include "candling_interlock_protocol.h"

#include "secrets.h"

#ifndef WIFI_SSID
#error "WIFI_SSID is missing from secrets.h"
#endif

#ifndef WIFI_PASSWORD
#error "WIFI_PASSWORD is missing from secrets.h"
#endif

#ifndef CONTROLLER_API_URL
#error "CONTROLLER_API_URL is missing from secrets.h"
#endif

#ifndef CONTROLLER_API_TOKEN
#error "CONTROLLER_API_TOKEN is missing from secrets.h"
#endif

// ==========================================================
// SMARTHATCHML ESP32 CONTROLLER
// FIRMWARE VERSION 0.9.1-dev
// SHT45 + LOCAL THERMOSTAT + ASYNCHRONOUS WIFI / HTTP COMMUNICATION
// ==========================================================

// FIRMWARE INFORMATION

const char* FIRMWARE_VERSION = "0.9.1-dev";
const char* DEVICE_ID = "SMARTHATCH_ESP32_001";

// ==========================================================
// HEATER CONTROL CONFIGURATION
// ==========================================================

// The thermostat always evaluates locally. Network communication and the
// physical output driver are separate from the temperature-control algorithm.
// GPIO26 is reserved for a relay-module bench test only:
// LOW = relay requested ON; HIGH = relay requested OFF.
// Never connect a heater or mains load during this development stage.

#ifndef SMARTHATCH_RELAY_BENCH_TEST
#define SMARTHATCH_RELAY_BENCH_TEST 0
#endif

const bool RELAY_BENCH_ENABLED = SMARTHATCH_RELAY_BENCH_TEST == 1;
const uint8_t RELAY_GPIO = 26;

void writeBenchRelay(bool on) {
    // The relay module is active-LOW. Always drive it to the safe HIGH/OFF
    // level when bench activation is disabled; only permit LOW/ON when the
    // explicit no-load bench-test build flag is enabled.
    const bool relayOn = RELAY_BENCH_ENABLED && on;
    digitalWrite(RELAY_GPIO, relayOn ? LOW : HIGH);
}

// Initial operating mode requested for development.
const bool HEATER_AUTOMATIC_MODE = true;

// Development setpoint. The incubation operating profile must be validated
// against the assembled enclosure before any physical heater is enabled.
const float HEATER_TARGET_TEMPERATURE_C = 37.50f;

// Total hysteresis width: 0.50 C.
// The control band is split evenly around the target:
// ON at/below target - 0.25 C; OFF at/above target + 0.25 C.
const float HEATER_HYSTERESIS_C = 0.50f;

// A valid SHT45 sample must be refreshed within three sensor intervals.
const unsigned long SENSOR_STALE_TIMEOUT_MS = 6000UL;

// Provisional software overtemperature cutoff. This is NOT independent
// hardware protection and is not sufficient by itself for heater activation.
const float HEATER_MAX_SAFE_TEMPERATURE_C = 39.0f;
const float MIN_MANUAL_TARGET_C = 30.0f;
const float MAX_MANUAL_TARGET_C = 38.0f;
float activeTargetC = HEATER_TARGET_TEMPERATURE_C;

// Physical heater feedback remains unknown until relay feedback hardware
// is installed and verified. Do not report the simulated command as actual.
const char* const HEATER_STATE = "unknown";
// HEATER CONTROLLER MODULE CONFIGURATION
const SmartHatch::HeaterConfig HEATER_CONFIG = {
    HEATER_TARGET_TEMPERATURE_C,
    HEATER_HYSTERESIS_C,
    HEATER_MAX_SAFE_TEMPERATURE_C,
    HEATER_AUTOMATIC_MODE
};

// The thermostat's requested heating demand is kept separate from the
// actual GPIO relay-output command.
enum class ControllerOperatingMode {
    Automatic,
    Manual
};

ControllerOperatingMode controllerOperatingMode =
    ControllerOperatingMode::Automatic;

bool manualHeaterCommandOn = false;
uint32_t controlVersion = 0;
bool controlCommandReceived = false;
bool manualLeaseWarningLogged = false;
bool manualOnRearmWarningLogged = false;

bool heaterDemandOn = false;

// Independent candling inhibit. This gates the heater output request without
// changing the thermostat's internal demand, operating mode, or setpoint.
SmartHatch::CandlingInterlock candlingInterlock;
bool candlingAcknowledgementPending = false;
bool candlingAcknowledgementPostedThisBoot = false;
bool candlingAcknowledgementInFlight = false;
char candlingAcknowledgementInFlightRequestId[65] = {0};
uint32_t candlingAcknowledgementInFlightRevision = 0;
uint32_t candlingAcknowledgementGeneration = 1;
uint32_t candlingAcknowledgementInFlightGeneration = 0;
unsigned long lastCandlingAcknowledgementAttempt = 0;
unsigned long lastControlAcknowledgementAttempt = 0;

bool controlAcknowledgementPending = false;
bool controlAcknowledgementInFlight = false;
uint32_t controlAcknowledgementInFlightVersion = 0;

bool heaterOutputCommandOn = false;

// Protocol v2 uses a persistent, revisioned interlock with no time-based
// expiry. The startup gate remains closed until the current server state is
// accepted, including an explicit inactive state.
const uint8_t CANDLING_INTERLOCK_PROTOCOL_VERSION = 2;
const unsigned long ACKNOWLEDGEMENT_RESULT_TIMEOUT_MS = 3000UL;
const char* heaterControlStatus = "initializing";
unsigned long lastSuccessfulSampleMillis = 0;
unsigned long lastHeaterStatusLog = 0;

// HARDWARE CONFIGURATION

#define SHT45_SDA 21
#define SHT45_SCL 22

// TIMING CONFIGURATION

const unsigned long SENSOR_INTERVAL_MS = 2000;
const unsigned long TELEMETRY_INTERVAL_MS = 5000;

// Dashboard commands are polled independently of environmental telemetry.
// The 500 ms interval is a target; actual response depends on Wi-Fi/HTTP latency.
const unsigned long COMMAND_POLL_INTERVAL_MS = 500;
const unsigned long COMMAND_WARNING_LOG_INTERVAL_MS = 5000;
const uint16_t COMMAND_CONNECT_TIMEOUT_MS = 350;
const uint16_t COMMAND_HTTP_TIMEOUT_MS = 500;

const unsigned long WIFI_RETRY_INTERVAL_MS = 10000;
const unsigned long SENSOR_RETRY_INTERVAL_MS = 5000;

const unsigned long HEATER_STATUS_LOG_INTERVAL_MS = 10000UL;

// Controller command polling renews this short communication lease.
// Wi-Fi loss or lease expiry invalidates it. A persisted Manual ON command
// cannot re-arm an invalidated lease: Manual OFF (or Automatic mode) must be
// accepted before Manual ON can be enabled again.
const unsigned long MANUAL_CONTROL_LEASE_MS = 15000UL;

// Starts invalidated so a persisted Manual ON command cannot energize the
// relay immediately after an ESP32 restart.
SmartHatch::ManualCommandLease manualCommandLease;

const uint16_t HTTP_TIMEOUT_MS = 1500;

// HARDWARE OBJECTS

Adafruit_SHT4x sht4;

// SYSTEM STATE

bool sht45Ready = false;
bool wifiWasConnected = false;
bool lastSampleValid = false;

float lastTemperature = 0.0;
float lastHumidity = 0.0;

const char* sensorStatus = "not_connected";

// TIMING STATE

unsigned long lastSensorRead = 0;
unsigned long lastSensorAttempt = 0;
unsigned long lastWiFiAttempt = 0;
unsigned long lastTelemetryAttempt = 0;
unsigned long lastCommandWarningLog = 0;

// Network work is performed by FreeRTOS tasks. The main Arduino loop owns
// sensor acquisition, thermostat evaluation, safety gating, and GPIO output.
constexpr size_t CONTROLLER_RESPONSE_BUFFER_SIZE = 2048;
constexpr size_t TELEMETRY_BUFFER_SIZE = 512;

struct ControllerResponseMessage {
    char json[CONTROLLER_RESPONSE_BUFFER_SIZE];
};

struct TelemetryMessage {
    char json[TELEMETRY_BUFFER_SIZE];
};

struct ControllerAcknowledgementMessage {
    bool acknowledgeControl;
    uint32_t controlVersion;
    char controlMode[12];
    char manualCommand[4];
    float targetTemperatureC;

    bool acknowledgeCandling;
    char candlingRequestId[65];
    uint32_t candlingRevision;
    bool candlingInhibit;
    bool heaterOutputCommandOff;
    uint32_t candlingAcknowledgementGeneration;
};

enum class AcknowledgementKind : uint8_t {
    Control,
    Candling
};

struct AcknowledgementResultMessage {
    AcknowledgementKind kind;
    bool success;
    uint32_t controlVersion;
    char candlingRequestId[65];
    uint32_t candlingRevision;
    bool candlingInhibit;
    uint32_t candlingAcknowledgementGeneration;
};

QueueHandle_t controllerResponseQueue = nullptr;
QueueHandle_t telemetryQueue = nullptr;
QueueHandle_t acknowledgementQueue = nullptr;
QueueHandle_t acknowledgementResultQueue = nullptr;


// ==========================================================
// WIFI INFORMATION
// ==========================================================

void printWiFiInformation() {

    Serial.println();
    Serial.println("================================");

    Serial.println("WIFI CONNECTION ESTABLISHED");

    Serial.print("SSID: ");
    Serial.println(WiFi.SSID());

    Serial.print("ESP32 IP: ");
    Serial.println(WiFi.localIP());

    Serial.print("Gateway: ");
    Serial.println(WiFi.gatewayIP());

    Serial.print("Signal Strength: ");
    Serial.print(WiFi.RSSI());
    Serial.println(" dBm");

    Serial.print("MAC Address: ");
    Serial.println(WiFi.macAddress());

    Serial.println("================================");
}


// ==========================================================
// WIFI INITIALIZATION
// ==========================================================

void initializeWiFi() {
    Serial.println();
    Serial.println("================================");
    Serial.println("STARTING WIFI CONNECTION (NON-BLOCKING)");
    Serial.print("Target Network: ");
    Serial.println(WIFI_SSID);

    WiFi.mode(WIFI_STA);
    WiFi.setHostname("smarthatch-esp32");
    WiFi.setAutoReconnect(true);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

    // Do not wait here. Sensor acquisition and thermostat operation must
    // start even when the access point or Raspberry Pi is unavailable.
    wifiWasConnected = false;
    lastWiFiAttempt = millis();
    Serial.println("WiFi connection started; local control will continue.");
    Serial.println("================================");
}

// ==========================================================
// WIFI CONNECTION MANAGEMENT
// ==========================================================

void maintainWiFiConnection() {

    if (WiFi.status() == WL_CONNECTED) {

        if (!wifiWasConnected) {

            wifiWasConnected = true;

            Serial.println("WiFi connection restored.");

            printWiFiInformation();
        }

        return;
    }

    if (wifiWasConnected) {

        wifiWasConnected = false;

        Serial.println();

        Serial.println("WARNING: WiFi disconnected.");

        // A manual ON command must not resume merely because Wi-Fi returns.
        // Require an accepted Manual OFF (or Automatic) command before a
        // subsequent Manual ON can be accepted.
        manualCommandLease.invalidate();
        manualOnRearmWarningLogged = false;

        if (
            controllerOperatingMode == ControllerOperatingMode::Manual &&
            manualHeaterCommandOn
        ) {
            manualLeaseWarningLogged = true;
            Serial.println(
                "Manual command lease invalidated by Wi-Fi loss. "
                "Manual OFF must be acknowledged before Manual ON can resume."
            );
        }

        Serial.println("Sensor monitoring continues.");
    }

    if (
        millis() - lastWiFiAttempt >=
        WIFI_RETRY_INTERVAL_MS
    ) {

        lastWiFiAttempt = millis();

        Serial.println("Attempting WiFi reconnection...");

        WiFi.reconnect();
    }
}


// ==========================================================
// SHT45 INITIALIZATION
// ==========================================================

bool initializeSHT45() {

    Serial.println();

    Serial.println("==============================");

    Serial.println("Initializing SHT45 sensor...");

    if (!sht4.begin(&Wire)) {

        sensorStatus = "not_connected";

        lastSampleValid = false;
        lastSuccessfulSampleMillis = 0;

        Serial.println("ERROR: SHT45 not detected.");

        Serial.println("Check I2C connections.");

        return false;
    }

    sht4.setPrecision(
        SHT4X_HIGH_PRECISION
    );

    sht4.setHeater(
        SHT4X_NO_HEATER
    );

    // Initialization alone is not a valid measurement.
    // Wait for a fresh successful sample before allowing a heat request.
    sensorStatus = "error";
    lastSampleValid = false;
    lastSuccessfulSampleMillis = 0;

    Serial.println("SHT45 successfully initialized.");

    Serial.println("I2C Address: 0x44");

    Serial.println("Temperature: Enabled");

    Serial.println("Humidity: Enabled");

    Serial.println("==============================");

    return true;
}


// ==========================================================
// SHT45 MEASUREMENT
// ==========================================================

bool readSHT45() {

    sensors_event_t humidityEvent;
    sensors_event_t temperatureEvent;

    if (
        !sht4.getEvent(
            &humidityEvent,
            &temperatureEvent
        )
    ) {

        Serial.println("ERROR: SHT45 measurement failed.");

        sensorStatus = "error";

        lastSampleValid = false;
        lastSuccessfulSampleMillis = 0;

        sht45Ready = false;

        lastSensorAttempt = millis();

        return false;
    }

    float temperature = temperatureEvent.temperature;

    float humidity = humidityEvent.relative_humidity;

    if (
        !isfinite(temperature) ||
        !isfinite(humidity) ||
        temperature < -40.0 ||
        temperature > 125.0 ||
        humidity < 0.0 ||
        humidity > 100.0
    ) {

        Serial.println("ERROR: Invalid SHT45 measurement.");

        sensorStatus = "error";

        lastSampleValid = false;
        lastSuccessfulSampleMillis = 0;

        return false;
    }

    lastTemperature = temperature;

    lastHumidity = humidity;

    lastSampleValid = true;
    lastSuccessfulSampleMillis = millis();

    sensorStatus = "ok";

    Serial.println();

    Serial.println("================================");

    Serial.println("SMARTHATCH ENVIRONMENT DATA");

    Serial.print("Temperature: ");
    Serial.print(lastTemperature, 2);
    Serial.println(" C");

    Serial.print("Humidity: ");
    Serial.print(lastHumidity, 2);
    Serial.println(" %");

    Serial.println("Sensor Status: OK");

    Serial.print("WiFi Status: ");

    Serial.println(
        WiFi.status() == WL_CONNECTED
        ? "CONNECTED"
        : "DISCONNECTED"
    );

    if (WiFi.status() == WL_CONNECTED) {

        Serial.print("WiFi RSSI: ");

        Serial.print(WiFi.RSSI());

        Serial.println(" dBm");
    }

    Serial.print("Uptime: ");

    Serial.print(millis() / 1000);

    Serial.println(" seconds");

    Serial.println("================================");

    return true;
}


// ==========================================================
// SERVER CONTROL COMMAND HANDLING
// ==========================================================

const char* getControllerOperatingModeName() {

    return controllerOperatingMode == ControllerOperatingMode::Automatic
        ? "automatic"
        : "manual";
}


void advanceCandlingAcknowledgementGeneration() {
    ++candlingAcknowledgementGeneration;
    if (candlingAcknowledgementGeneration == 0) {
        candlingAcknowledgementGeneration = 1;
    }

    // Any queued or in-flight acknowledgement from the previous generation
    // may still finish on the network task, but its result must be ignored.
    candlingAcknowledgementInFlight = false;
    candlingAcknowledgementInFlightRequestId[0] = '\0';
    candlingAcknowledgementInFlightRevision = 0;
    candlingAcknowledgementInFlightGeneration = 0;
    candlingAcknowledgementPostedThisBoot = false;
}

void invalidateCandlingInterlockAuthorization(const char* reason) {
    const bool wasAuthorized = candlingInterlock.isServerAcknowledged();

    candlingInterlock.invalidateAuthorization();
    advanceCandlingAcknowledgementGeneration();

    // Wait for a complete, valid interlock state before posting another ACK.
    candlingAcknowledgementPending = false;

    if (wasAuthorized && reason != nullptr) {
        Serial.print("Candling interlock authorization revoked: ");
        Serial.println(reason);
    }
}

bool applyCandlingInterlockFromDocument(
    StaticJsonDocument<2048>& document,
    bool* acknowledgementRequired = nullptr
) {
    if (acknowledgementRequired != nullptr) {
        *acknowledgementRequired = false;
    }

    JsonObject interlock = document["candling_interlock"].as<JsonObject>();
    if (interlock.isNull()) {
        invalidateCandlingInterlockAuthorization(
            "missing or non-object candling_interlock response"
        );
        Serial.println("Rejected response without a valid candling_interlock object.");
        return false;
    }

    SmartHatch::CandlingInterlockResponseFields fields = {};

    JsonVariant protocolVersion = interlock["protocol_version"];
    fields.present = true;
    fields.protocolVersionValid = protocolVersion.is<uint32_t>();
    if (fields.protocolVersionValid) {
        fields.protocolVersion = protocolVersion.as<uint32_t>();
    }

    JsonVariant requestId = interlock["request_id"];
    fields.requestIdValid = requestId.is<const char*>();
    if (fields.requestIdValid) {
        fields.requestId = requestId.as<const char*>();
    }

    JsonVariant revision = interlock["revision"];
    fields.revisionValid = revision.is<uint32_t>();
    if (fields.revisionValid) {
        fields.revision = revision.as<uint32_t>();
    }

    JsonVariant inhibit = interlock["inhibit"];
    fields.inhibitValid = inhibit.is<bool>();
    if (fields.inhibitValid) {
        fields.inhibit = inhibit.as<bool>();
    }

    JsonVariant acknowledged = interlock["acknowledged"];
    fields.acknowledgedValid = acknowledged.is<bool>();
    if (fields.acknowledgedValid) {
        fields.acknowledged = acknowledged.as<bool>();
    }

    JsonVariant acknowledgedRequestId = interlock["acknowledged_request_id"];
    fields.acknowledgedRequestIdValid =
        acknowledgedRequestId.is<const char*>();
    if (fields.acknowledgedRequestIdValid) {
        fields.acknowledgedRequestId =
            acknowledgedRequestId.as<const char*>();
    }

    JsonVariant acknowledgedRevision = interlock["acknowledged_revision"];
    fields.acknowledgedRevisionValid =
        acknowledgedRevision.is<uint32_t>();
    if (fields.acknowledgedRevisionValid) {
        fields.acknowledgedRevision =
            acknowledgedRevision.as<uint32_t>();
    }

    JsonVariant acknowledgedInhibit = interlock["acknowledged_inhibit"];
    fields.acknowledgedInhibitValid = acknowledgedInhibit.is<bool>();
    if (fields.acknowledgedInhibitValid) {
        fields.acknowledgedInhibit = acknowledgedInhibit.as<bool>();
    }

    JsonVariant acknowledgedDeviceId = interlock["acknowledged_device_id"];
    fields.acknowledgedDeviceIdValid =
        acknowledgedDeviceId.is<const char*>();
    if (fields.acknowledgedDeviceIdValid) {
        fields.acknowledgedDeviceId =
            acknowledgedDeviceId.as<const char*>();
    }

    SmartHatch::ValidatedCandlingInterlockState validated = {};
    if (!SmartHatch::validateCandlingInterlockResponse(
            fields,
            DEVICE_ID,
            CANDLING_INTERLOCK_PROTOCOL_VERSION,
            &validated
        )) {
        invalidateCandlingInterlockAuthorization(
            "protocol mismatch or malformed interlock state"
        );
        Serial.println(
            "Rejected malformed, unsupported, or incomplete candling interlock state."
        );
        return false;
    }

    bool stateChanged = false;
    if (!candlingInterlock.applyCommand(
            validated.requestId,
            validated.revision,
            validated.inhibit,
            &stateChanged
        )) {
        invalidateCandlingInterlockAuthorization(
            "stale, conflicting, or invalid interlock revision"
        );
        Serial.println(
            "Rejected stale, conflicting, or invalid candling interlock revision."
        );
        return false;
    }

    // A changed desired state always starts a new acknowledgement generation.
    // Late HTTP results from an older revision cannot authorize this state.
    if (stateChanged) {
        advanceCandlingAcknowledgementGeneration();
    }

    candlingInterlock.setServerAcknowledged(
        !stateChanged &&
        validated.acknowledgementMatches &&
        candlingAcknowledgementPostedThisBoot
    );

    // A fresh boot or changed state requires an acknowledgement POST from this
    // boot, even if the Pi still contains a matching acknowledgement from an
    // earlier firmware session.
    candlingAcknowledgementPending =
        stateChanged ||
        !validated.acknowledgementMatches ||
        !candlingAcknowledgementPostedThisBoot;

    if (acknowledgementRequired != nullptr) {
        *acknowledgementRequired = candlingAcknowledgementPending;
    }

    if (stateChanged) {
        Serial.println();
        Serial.println("========== CANDLING HEATER INTERLOCK ==========");
        Serial.println("Protocol version: 2");
        Serial.print("Revision: ");
        Serial.println(validated.revision);
        Serial.print("Request ID: ");
        Serial.println(validated.requestId);
        Serial.print("Heater inhibit: ");
        Serial.println(validated.inhibit ? "ACTIVE" : "RELEASED");
        Serial.println("Interlock synchronized with Raspberry Pi.");
        Serial.println("Thermostat mode and setpoint remain unchanged.");
        Serial.println("===============================================");
    }

    return true;
}

bool applyControlCommandFromResponse(
    const String& response,
    bool* acknowledgementRequired = nullptr,
    bool* candlingAcknowledgementRequired = nullptr
) {

    if (acknowledgementRequired != nullptr) {
        *acknowledgementRequired = false;
    }
    if (candlingAcknowledgementRequired != nullptr) {
        *candlingAcknowledgementRequired = false;
    }

    StaticJsonDocument<2048> document;

    DeserializationError error = deserializeJson(
        document,
        response
    );

    if (error) {

        invalidateCandlingInterlockAuthorization(
            "control response JSON parsing failed"
        );

        Serial.print("Control response JSON error: ");
        Serial.println(error.c_str());

        return false;
    }

    // Process the independent candling request before validating thermostat
    // fields. A malformed heater command must never prevent an active inhibit
    // from being applied.
    applyCandlingInterlockFromDocument(
        document,
        candlingAcknowledgementRequired
    );

    JsonObject command = document["command"].as<JsonObject>();

    if (command.isNull()) {
        Serial.println("No heater command was included in the API response.");
        return false;
    }

    if (
        !command.containsKey("version") ||
        !command.containsKey("mode") ||
        !command.containsKey("manual_command") ||
        !command.containsKey("target_temperature_c")
    ) {
        Serial.println("Control response is missing required fields.");
        return false;
    }

    uint32_t receivedVersion = command["version"] | 0UL;

    const char* receivedMode = command["mode"] | "";
    const char* receivedManualCommand =
        command["manual_command"] | "off";

    if (
        receivedMode == nullptr ||
        receivedManualCommand == nullptr
    ) {
        Serial.println("Control response is missing required fields.");
        return false;
    }

    if (!command["version"].is<uint32_t>() || receivedVersion == 0 || receivedVersion < controlVersion) {
        Serial.println("Ignored an outdated heater control command.");
        return false;
    }

    ControllerOperatingMode nextMode;

    if (strcmp(receivedMode, "automatic") == 0) {

        nextMode = ControllerOperatingMode::Automatic;

        if (strcmp(receivedManualCommand, "off") != 0) {
            Serial.println("Rejected invalid automatic-mode command.");
            return false;
        }

    } else if (strcmp(receivedMode, "manual") == 0) {

        nextMode = ControllerOperatingMode::Manual;

        if (
            strcmp(receivedManualCommand, "on") != 0 &&
            strcmp(receivedManualCommand, "off") != 0
        ) {
            Serial.println("Rejected invalid manual heater command.");
            return false;
        }

    } else {

        Serial.println("Rejected unknown controller operating mode.");
        return false;
    }

    JsonVariant targetValue = command["target_temperature_c"];
    if (!targetValue.is<float>() || targetValue.is<bool>()) return false;
    const float nextTarget = targetValue.as<float>();
    if (!isfinite(nextTarget) || nextTarget < MIN_MANUAL_TARGET_C ||
        nextTarget > MAX_MANUAL_TARGET_C ||
        fabsf(nextTarget * 10.0f - roundf(nextTarget * 10.0f)) > 0.001f ||
        (nextMode == ControllerOperatingMode::Automatic && nextTarget != HEATER_TARGET_TEMPERATURE_C)) {
        Serial.println("Rejected invalid thermostat target.");
        return false;
    }
    bool nextManualCommandOn =
        strcmp(receivedManualCommand, "on") == 0;

    bool changed =
        receivedVersion != controlVersion ||
        nextMode != controllerOperatingMode ||
        nextManualCommandOn != manualHeaterCommandOn ||
        nextTarget != activeTargetC;

    if (controlCommandReceived && receivedVersion == controlVersion && changed) {
        Serial.println("Rejected conflicting command with unchanged version.");
        return false;
    }

    const uint32_t commandReceivedAt =
        static_cast<uint32_t>(millis());

    if (!manualCommandLease.acceptCommand(
            nextMode == ControllerOperatingMode::Manual,
            nextManualCommandOn,
            commandReceivedAt,
            static_cast<uint32_t>(MANUAL_CONTROL_LEASE_MS)
        )) {
        if (!manualOnRearmWarningLogged) {
            Serial.println(
                "Rejected Manual ON command: the previous lease was "
                "invalidated. Send Manual OFF and wait for its acknowledgement "
                "before enabling Manual ON again."
            );
            manualOnRearmWarningLogged = true;
        }
        return false;
    }

    if (changed) heaterDemandOn = false;
    activeTargetC = nextTarget;
    controllerOperatingMode = nextMode;
    manualHeaterCommandOn = nextManualCommandOn;
    controlVersion = receivedVersion;

    // Repeated polling renews an active lease, but only while it remains valid.
    // After Wi-Fi loss or expiry, Manual ON is rejected until a safe OFF
    // (or Automatic) command is accepted.
    controlCommandReceived = true;
    manualLeaseWarningLogged = false;
    manualOnRearmWarningLogged = false;

    // Ask the server to record an acknowledgement only when it has not
    // already acknowledged this exact command for this controller.
    if (acknowledgementRequired != nullptr) {
        bool serverAcknowledged = command["acknowledged"] | false;
        const char* acknowledgedDeviceId =
            command["acknowledged_device_id"] | "";

        *acknowledgementRequired = (
            changed || !serverAcknowledged ||
            acknowledgedDeviceId == nullptr ||
            strcmp(acknowledgedDeviceId, DEVICE_ID) != 0
        );
    }

    if (changed) {

        Serial.println();
        Serial.println("========== REMOTE HEATER CONTROL ==========");

        Serial.print("Control Version: ");
        Serial.println(controlVersion);

        Serial.print("Operating Mode: ");
        Serial.println(getControllerOperatingModeName());

        Serial.print("Manual Request: ");
        Serial.println(manualHeaterCommandOn ? "ENABLED" : "DISABLED");
        Serial.print("Active target: "); Serial.println(activeTargetC, 1);
        Serial.println(RELAY_BENCH_ENABLED ? "Relay bench output enabled; NO LOAD" : "Physical Relay: DISABLED");

        Serial.println("===========================================");
    }

    return true;
}

// ==========================================================
// LOCAL THERMOSTAT CONTROL
// ==========================================================

float getHeaterLowerThresholdC() {
    SmartHatch::HeaterConfig config = HEATER_CONFIG;
    config.targetTemperatureC = activeTargetC;
    return SmartHatch::getLowerThreshold(config);
}

float getHeaterUpperThresholdC() {
    SmartHatch::HeaterConfig config = HEATER_CONFIG;
    config.targetTemperatureC = activeTargetC;
    return SmartHatch::getUpperThreshold(config);
}


bool hasFreshValidSensorReading(unsigned long currentMillis) {

    return (
        sht45Ready &&
        lastSampleValid &&
        strcmp(sensorStatus, "ok") == 0 &&
        lastSuccessfulSampleMillis != 0 &&
        currentMillis - lastSuccessfulSampleMillis <=
            SENSOR_STALE_TIMEOUT_MS
    );
}


void printHeaterControlStatus(unsigned long currentMillis) {
    if (
        currentMillis - lastHeaterStatusLog <
        HEATER_STATUS_LOG_INTERVAL_MS
    ) {
        return;
    }

    lastHeaterStatusLog = currentMillis;

    Serial.println();
    Serial.println("================================");
    Serial.println("LOCAL THERMOSTAT STATUS");

    Serial.print("Operating Mode: ");
    Serial.println(getControllerOperatingModeName());

    if (controllerOperatingMode == ControllerOperatingMode::Manual) {
        if (manualCommandLease.isValid(
                static_cast<uint32_t>(currentMillis),
                static_cast<uint32_t>(MANUAL_CONTROL_LEASE_MS)
            )) {
            Serial.println("Manual Command Lease: VALID");
        } else {
            Serial.println("Manual Command Lease: INVALID / EXPIRED - OUTPUT OFF");
        }
    } else {
        Serial.println("Manual Command Lease: NOT APPLICABLE");
    }

    Serial.print("Control Version: ");
    Serial.println(controlVersion);

    Serial.print("Control Status: ");
    Serial.println(heaterControlStatus);

    Serial.print("Target Temperature: ");
    Serial.print(activeTargetC, 2);
    Serial.println(" C (development setpoint)");

    Serial.print("Hysteresis: ");
    Serial.print(HEATER_HYSTERESIS_C, 2);
    Serial.println(" C total band");

    Serial.print("Heating ON threshold: ");
    Serial.print(getHeaterLowerThresholdC(), 2);
    Serial.println(" C or lower");

    Serial.print("Heating OFF threshold: ");
    Serial.print(getHeaterUpperThresholdC(), 2);
    Serial.println(" C or higher");

    if (hasFreshValidSensorReading(currentMillis)) {
        Serial.print("Current Temperature: ");
        Serial.print(lastTemperature, 2);
        Serial.println(" C");
        Serial.print("Current Humidity: ");
        Serial.print(lastHumidity, 2);
        Serial.println(" %");
    } else {
        Serial.println("Sensor Reading: INVALID / STALE - HEATING DEMAND OFF");
    }

    Serial.print("Thermostat Heating Demand: ");
    Serial.println(heaterDemandOn ? "ON" : "OFF");

    Serial.print("GPIO26 Relay Output Command: ");
    Serial.println(heaterOutputCommandOn ? "ON" : "OFF");
    Serial.println(
        RELAY_BENCH_ENABLED
            ? "Relay Output Mode: BENCH TEST ONLY - NO LOAD"
            : "Relay Output Mode: DISABLED"
    );

    Serial.print("Candling Interlock: ");
    if (!candlingInterlock.isSynchronized()) {
        Serial.println("UNSYNCHRONIZED - STARTUP HEATER OUTPUT INHIBITED");
    } else if (!candlingInterlock.isServerAcknowledged()) {
        Serial.println("WAITING FOR SERVER ACK - HEATER OUTPUT INHIBITED");
    } else {
        Serial.println(
            candlingInterlock.requestedInhibit()
                ? "ACTIVE - HEATER OUTPUT INHIBITED"
                : "SYNCHRONIZED - NO CANDLING INHIBIT"
        );
    }
    Serial.println("Actual Heater Feedback: UNKNOWN");
    Serial.println("Software Cutoff: PROVISIONAL; hardware cutoff still required");
    Serial.println("================================");
}


void updateHeaterController(unsigned long currentMillis) {
    const bool manualModeSelected =
        controllerOperatingMode == ControllerOperatingMode::Manual;

    bool manualLeaseValid = false;
    if (manualModeSelected) {
        manualLeaseValid = manualCommandLease.isValid(
            static_cast<uint32_t>(currentMillis),
            static_cast<uint32_t>(MANUAL_CONTROL_LEASE_MS)
        );

        if (!manualLeaseValid && !manualLeaseWarningLogged) {
            Serial.println();
            Serial.println(
                "WARNING: Manual control lease expired or was invalidated. "
                "Heater demand forced OFF."
            );
            manualLeaseWarningLogged = true;
        }
    }

    const bool sensorFresh = hasFreshValidSensorReading(currentMillis);

    SmartHatch::HeaterConfig activeConfig = HEATER_CONFIG;
    activeConfig.targetTemperatureC = activeTargetC;
    activeConfig.automaticMode = !manualModeSelected;

    SmartHatch::HeaterInput input = {
        lastTemperature,
        sensorFresh,
        heaterDemandOn,
        manualModeSelected && manualLeaseValid,
        manualHeaterCommandOn
    };

    const SmartHatch::HeaterResult result =
        SmartHatch::evaluateHeater(activeConfig, input);

    const bool demandChanged = result.commandOn != heaterDemandOn;
    const char* nextStatus = SmartHatch::getStatusName(result.status);
    const bool statusChanged = strcmp(nextStatus, heaterControlStatus) != 0;

    heaterDemandOn = result.commandOn;
    heaterControlStatus = nextStatus;

    // Automatic thermostat control is local and remains authorized without
    // Wi-Fi. Manual control requires its renewable, non-expired command lease.
    const bool controlAuthorityValid =
        !manualModeSelected || manualLeaseValid;

    const bool candlingInhibitActive = candlingInterlock.isActive();

    const bool relayBenchRequest =
        RELAY_BENCH_ENABLED &&
        heaterDemandOn &&
        controlAuthorityValid &&
        sensorFresh &&
        !candlingInhibitActive;

    heaterOutputCommandOn = relayBenchRequest;
    writeBenchRelay(relayBenchRequest);

    static bool previousBenchRequest = false;
    if (relayBenchRequest != previousBenchRequest) {
        Serial.print("GPIO26 relay bench command: ");
        Serial.println(
            relayBenchRequest
                ? "LOW / relay module requested ON"
                : "HIGH / relay module requested OFF"
        );
        previousBenchRequest = relayBenchRequest;
    }

    if (demandChanged || statusChanged) {
        Serial.println();
        Serial.println("========== THERMOSTAT UPDATE ==========");
        Serial.print("Operating Mode: ");
        Serial.println(getControllerOperatingModeName());
        Serial.print("Control Status: ");
        Serial.println(heaterControlStatus);
        Serial.print("Heating Demand: ");
        Serial.println(heaterDemandOn ? "ON" : "OFF");
        Serial.print("Relay Output Command: ");
        Serial.println(heaterOutputCommandOn ? "ON" : "OFF");
        Serial.println("Actual Heater Feedback: UNKNOWN");
        Serial.println("=======================================");
    }

    printHeaterControlStatus(currentMillis);
}

// ==========================================================
// CREATE TELEMETRY JSON
// ==========================================================

String createTelemetryPayload() {

    String payload;

    payload.reserve(384);

    payload += "{";

    payload += "\"device_id\":\"";
    payload += DEVICE_ID;
    payload += "\",";

    payload += "\"temperature_c\":";

    if (
        lastSampleValid &&
        strcmp(sensorStatus, "ok") == 0
    ) {

        payload += String(lastTemperature, 2);

    } else {

        payload += "null";
    }

    payload += ",";

    payload += "\"humidity_percent\":";

    if (
        lastSampleValid &&
        strcmp(sensorStatus, "ok") == 0
    ) {

        payload += String(lastHumidity, 2);

    } else {

        payload += "null";
    }

    payload += ",";

    // heater_command is the thermostat's requested heating demand.
    // heater_state remains "unknown" because no physical heater-feedback
    // sensor/contact is installed. Never claim that the heater is ON merely
    // because the thermostat requests heat.
    payload += "\"heater_command\":\"";
    payload += heaterDemandOn ? "on" : "off";
    payload += "\",";
    payload += "\"control_version\":";
    payload += String(controlVersion);
    payload += ",";
    payload += "\"control_mode\":\"";
    payload += getControllerOperatingModeName();
    payload += "\",";
    payload += "\"manual_command\":\"";
    payload += manualHeaterCommandOn ? "on" : "off";
    payload += "\",";
    payload += "\"target_temperature_c\":";
    payload += String(activeTargetC, 1);
    payload += ",";
    payload += "\"heater_state\":\"";
    payload += HEATER_STATE;
    payload += "\",";

    payload += "\"sensor_status\":\"";
    payload += sensorStatus;
    payload += "\",";

    payload += "\"wifi_rssi_dbm\":";
    payload += String(WiFi.RSSI());
    payload += ",";

    payload += "\"uptime_ms\":";
    payload += String((unsigned long)millis());
    payload += ",";

    payload += "\"firmware_version\":\"";
    payload += FIRMWARE_VERSION;
    payload += "\"";

    payload += "}";

    return payload;
}


// ==========================================================
// NETWORK MESSAGE QUEUES
// ==========================================================

bool queueControllerResponse(const String& response) {
    if (controllerResponseQueue == nullptr || response.length() == 0) {
        return false;
    }

    if (response.length() >= CONTROLLER_RESPONSE_BUFFER_SIZE) {
        Serial.println("WARNING: Controller response exceeded the queue buffer; ignored.");
        return false;
    }

    ControllerResponseMessage message = {};
    response.toCharArray(message.json, sizeof(message.json));
    return xQueueOverwrite(controllerResponseQueue, &message) == pdPASS;
}


bool queueTelemetryPayload(const String& payload) {
    if (telemetryQueue == nullptr || payload.length() == 0) {
        return false;
    }

    if (payload.length() >= TELEMETRY_BUFFER_SIZE) {
        Serial.println("WARNING: Telemetry payload exceeded the queue buffer; ignored.");
        return false;
    }

    TelemetryMessage message = {};
    payload.toCharArray(message.json, sizeof(message.json));
    return xQueueOverwrite(telemetryQueue, &message) == pdPASS;
}


void logCommandCommunicationWarning(const String& message) {
    const unsigned long currentMillis = millis();
    if (
        currentMillis - lastCommandWarningLog >=
        COMMAND_WARNING_LOG_INTERVAL_MS
    ) {
        lastCommandWarningLog = currentMillis;
        Serial.print("COMMUNICATION WARNING: ");
        Serial.println(message);
    }
}


String getControllerCommandUrl() {
    String url = String(CONTROLLER_API_URL);

    while (url.endsWith("/")) {
        url.remove(url.length() - 1);
    }

    const String telemetrySuffix = "/telemetry";
    if (!url.endsWith(telemetrySuffix)) {
        return String();
    }

    url.remove(url.length() - telemetrySuffix.length());
    url += "/command";
    return url;
}


// ==========================================================
// NETWORK TASK: COMMAND POLLING AND ACKNOWLEDGEMENTS
// ==========================================================

bool sendTelemetryPayload(const char* payload);

bool sendControllerCommandAcknowledgement(
    const ControllerAcknowledgementMessage& message
) {
    if (WiFi.status() != WL_CONNECTED || !message.acknowledgeControl) {
        return false;
    }

    const String commandUrl = getControllerCommandUrl();
    if (commandUrl.length() == 0) {
        logCommandCommunicationWarning(
            "Telemetry URL must end with /telemetry to derive command URL."
        );
        return false;
    }

    const String acknowledgementUrl = commandUrl + "/ack";
    WiFiClient client;
    HTTPClient http;
    http.setConnectTimeout(COMMAND_CONNECT_TIMEOUT_MS);
    http.setTimeout(COMMAND_HTTP_TIMEOUT_MS);

    if (!http.begin(client, acknowledgementUrl)) {
        logCommandCommunicationWarning(
            "Command acknowledgement HTTP initialization failed."
        );
        return false;
    }

    http.addHeader("Content-Type", "application/json");
    http.addHeader(
        "Authorization",
        String("Bearer ") + CONTROLLER_API_TOKEN
    );

    String payload;
    payload.reserve(192);
    payload += "{\"device_id\":\"";
    payload += DEVICE_ID;
    payload += "\",\"control_version\":";
    payload += String(message.controlVersion);
    payload += ",\"control_mode\":\"";
    payload += message.controlMode;
    payload += "\",\"manual_command\":\"";
    payload += message.manualCommand;
    payload += "\",\"target_temperature_c\":";
    payload += String(message.targetTemperatureC, 1);
    payload += "}";

    const int httpCode = http.POST(payload);
    const bool acknowledged = httpCode == 200;

    if (acknowledged) {
        Serial.print("Dashboard command acknowledged. Version: ");
        Serial.println(message.controlVersion);
    } else if (httpCode > 0) {
        logCommandCommunicationWarning(
            String("Command acknowledgement not accepted. HTTP: ") + String(httpCode)
        );
    } else {
        logCommandCommunicationWarning(
            String("Command acknowledgement request failed: ") +
            http.errorToString(httpCode)
        );
    }

    http.end();
    return acknowledged;
}


bool sendCandlingInterlockAcknowledgement(
    const ControllerAcknowledgementMessage& message
) {
    if (WiFi.status() != WL_CONNECTED || !message.acknowledgeCandling) {
        return false;
    }

    String commandUrl = getControllerCommandUrl();
    const String commandSuffix = "/command";
    if (commandUrl.length() == 0 || !commandUrl.endsWith(commandSuffix)) {
        logCommandCommunicationWarning(
            "Unable to derive candling acknowledgement URL."
        );
        return false;
    }

    commandUrl.remove(commandUrl.length() - commandSuffix.length());
    commandUrl += "/candling/ack";

    WiFiClient client;
    HTTPClient http;
    http.setConnectTimeout(COMMAND_CONNECT_TIMEOUT_MS);
    http.setTimeout(COMMAND_HTTP_TIMEOUT_MS);

    if (!http.begin(client, commandUrl)) {
        logCommandCommunicationWarning(
            "Candling acknowledgement HTTP initialization failed."
        );
        return false;
    }

    http.addHeader("Content-Type", "application/json");
    http.addHeader(
        "Authorization",
        String("Bearer ") + CONTROLLER_API_TOKEN
    );

    String payload;
    payload.reserve(256);
    payload += "{\"device_id\":\"";
    payload += DEVICE_ID;
    payload += "\",\"request_id\":\"";
    payload += message.candlingRequestId;
    payload += "\",\"revision\":";
    payload += String(message.candlingRevision);
    payload += ",\"inhibit\":";
    payload += message.candlingInhibit ? "true" : "false";
    payload += ",\"heater_output_command_off\":";
    payload += message.heaterOutputCommandOff ? "true" : "false";
    payload += "}";

    const int httpCode = http.POST(payload);
    const bool acknowledged = httpCode == 200;

    if (acknowledged) {
        Serial.print("Candling interlock acknowledgement accepted. State: ");
        Serial.println(message.candlingInhibit ? "INHIBITED" : "RELEASED");
    } else if (httpCode > 0) {
        logCommandCommunicationWarning(
            String("Candling acknowledgement rejected. HTTP: ") + String(httpCode)
        );
    } else {
        logCommandCommunicationWarning(
            String("Candling acknowledgement request failed: ") +
            http.errorToString(httpCode)
        );
    }

    http.end();
    return acknowledged;
}


void publishAcknowledgementResult(
    AcknowledgementKind kind,
    bool success,
    const ControllerAcknowledgementMessage& message
) {
    if (acknowledgementResultQueue == nullptr) {
        return;
    }

    AcknowledgementResultMessage result = {};
    result.kind = kind;
    result.success = success;
    result.controlVersion = message.controlVersion;
    strncpy(
        result.candlingRequestId,
        message.candlingRequestId,
        sizeof(result.candlingRequestId) - 1
    );
    result.candlingRevision = message.candlingRevision;
    result.candlingInhibit = message.candlingInhibit;
    result.candlingAcknowledgementGeneration =
        message.candlingAcknowledgementGeneration;
    xQueueSend(acknowledgementResultQueue, &result, pdMS_TO_TICKS(20));
}


bool pollControllerCommand() {
    if (WiFi.status() != WL_CONNECTED) {
        return false;
    }

    if (
        strlen(CONTROLLER_API_TOKEN) != 64 ||
        strlen(CONTROLLER_API_URL) == 0
    ) {
        logCommandCommunicationWarning("Controller API configuration is invalid.");
        return false;
    }

    const String commandUrl = getControllerCommandUrl();
    if (commandUrl.length() == 0) {
        logCommandCommunicationWarning(
            "Unable to derive command polling URL from telemetry URL."
        );
        return false;
    }

    WiFiClient client;
    HTTPClient http;
    http.setConnectTimeout(COMMAND_CONNECT_TIMEOUT_MS);
    http.setTimeout(COMMAND_HTTP_TIMEOUT_MS);

    if (!http.begin(client, commandUrl)) {
        logCommandCommunicationWarning(
            "Command polling HTTP initialization failed."
        );
        return false;
    }

    http.addHeader(
        "Authorization",
        String("Bearer ") + CONTROLLER_API_TOKEN
    );
    http.addHeader("Cache-Control", "no-cache");

    const int httpCode = http.GET();
    bool queued = false;

    if (httpCode == 200) {
        const String response = http.getString();
        queued = queueControllerResponse(response);
        if (!queued) {
            logCommandCommunicationWarning(
                "Unable to queue the latest controller command response."
            );
        }
    } else if (httpCode > 0) {
        logCommandCommunicationWarning(
            String("Command polling HTTP response: ") + String(httpCode)
        );
    } else {
        logCommandCommunicationWarning(
            String("Command polling request failed: ") + http.errorToString(httpCode)
        );
    }

    http.end();
    return queued;
}


void controllerCommunicationTask(void* parameter) {
    (void)parameter;
    unsigned long lastPollAttempt = millis() - COMMAND_POLL_INTERVAL_MS;

    for (;;) {
        if (WiFi.status() == WL_CONNECTED) {
            ControllerAcknowledgementMessage acknowledgement = {};

            // Send queued acknowledgements before the next poll so the Pi
            // can observe the applied command/interlock promptly.
            if (
                acknowledgementQueue != nullptr &&
                xQueueReceive(acknowledgementQueue, &acknowledgement, 0) == pdTRUE
            ) {
                if (acknowledgement.acknowledgeControl) {
                    const bool success = sendControllerCommandAcknowledgement(
                        acknowledgement
                    );
                    publishAcknowledgementResult(
                        AcknowledgementKind::Control,
                        success,
                        acknowledgement
                    );
                }

                if (acknowledgement.acknowledgeCandling) {
                    const bool success = sendCandlingInterlockAcknowledgement(
                        acknowledgement
                    );
                    publishAcknowledgementResult(
                        AcknowledgementKind::Candling,
                        success,
                        acknowledgement
                    );
                }
            }

            const unsigned long now = millis();
            if (now - lastPollAttempt >= COMMAND_POLL_INTERVAL_MS) {
                lastPollAttempt = now;
                pollControllerCommand();
            }

            // Use this same network task for telemetry so command and
            // telemetry responses cannot race and overwrite one another
            // out of order in the shared response queue.
            TelemetryMessage telemetry = {};
            if (
                telemetryQueue != nullptr &&
                xQueueReceive(telemetryQueue, &telemetry, 0) == pdTRUE
            ) {
                sendTelemetryPayload(telemetry.json);
            }
        }

        vTaskDelay(pdMS_TO_TICKS(10));
    }
}


// ==========================================================
// NETWORK TASK: TELEMETRY
// ==========================================================

bool sendTelemetryPayload(const char* payload) {
    if (WiFi.status() != WL_CONNECTED) {
        return false;
    }

    if (
        strlen(CONTROLLER_API_TOKEN) != 64 ||
        strlen(CONTROLLER_API_URL) == 0
    ) {
        Serial.println("ERROR: Controller API configuration is invalid.");
        return false;
    }

    WiFiClient client;
    HTTPClient http;
    http.setConnectTimeout(HTTP_TIMEOUT_MS);
    http.setTimeout(HTTP_TIMEOUT_MS);

    if (!http.begin(client, CONTROLLER_API_URL)) {
        Serial.println("ERROR: Telemetry HTTP initialization failed.");
        return false;
    }

    http.addHeader("Content-Type", "application/json");
    http.addHeader(
        "Authorization",
        String("Bearer ") + CONTROLLER_API_TOKEN
    );

    const String requestPayload(payload);
    const int httpCode = http.POST(requestPayload);
    bool success = false;

    if (httpCode == 201) {
        const String response = http.getString();
        if (response.length() > 0) {
            queueControllerResponse(response);
        }
        success = true;
    } else if (httpCode > 0) {
        Serial.print("WARNING: Telemetry rejected. HTTP: ");
        Serial.println(httpCode);
    } else {
        Serial.print("WARNING: Telemetry request failed: ");
        Serial.println(http.errorToString(httpCode));
    }

    http.end();
    return success;
}




// ==========================================================
// MAIN-LOOP MESSAGE HANDLING
// ==========================================================

void processControllerResponses() {
    if (controllerResponseQueue == nullptr) {
        return;
    }

    // Static storage avoids placing the 2 KB response buffer on the Arduino
    // loop task's stack alongside the JSON document used during parsing.
    static ControllerResponseMessage response = {};
    while (xQueueReceive(controllerResponseQueue, &response, 0) == pdTRUE) {
        bool acknowledgementRequired = false;
        bool candlingAcknowledgementRequired = false;

        const bool commandAccepted = applyControlCommandFromResponse(
            String(response.json),
            &acknowledgementRequired,
            &candlingAcknowledgementRequired
        );

        if (commandAccepted) {
            controlAcknowledgementPending = acknowledgementRequired;
        }

        if (commandAccepted || candlingAcknowledgementRequired) {
            // Apply a new heater command and/or candling inhibit immediately
            // in the control loop before any acknowledgement is transmitted.
            updateHeaterController(millis());
        }
    }
}


void processAcknowledgementResults() {
    if (acknowledgementResultQueue == nullptr) {
        return;
    }

    AcknowledgementResultMessage result = {};
    while (xQueueReceive(acknowledgementResultQueue, &result, 0) == pdTRUE) {
        if (result.kind == AcknowledgementKind::Control) {
            if (
                controlAcknowledgementInFlight &&
                result.controlVersion == controlAcknowledgementInFlightVersion
            ) {
                controlAcknowledgementInFlight = false;
            }

            if (result.success && result.controlVersion == controlVersion) {
                controlAcknowledgementPending = false;
            } else if (result.controlVersion == controlVersion) {
                controlAcknowledgementPending = true;
            }
        } else {
            const bool generationMatches =
                result.candlingAcknowledgementGeneration ==
                    candlingAcknowledgementGeneration;

            const bool matchesInFlight =
                generationMatches &&
                candlingAcknowledgementInFlight &&
                result.candlingAcknowledgementGeneration ==
                    candlingAcknowledgementInFlightGeneration &&
                result.candlingRevision == candlingAcknowledgementInFlightRevision &&
                strcmp(
                    result.candlingRequestId,
                    candlingAcknowledgementInFlightRequestId
                ) == 0;

            if (matchesInFlight) {
                candlingAcknowledgementInFlight = false;
                candlingAcknowledgementInFlightRequestId[0] = '\0';
                candlingAcknowledgementInFlightRevision = 0;
                candlingAcknowledgementInFlightGeneration = 0;
            }

            const bool matchesCurrentRequest =
                generationMatches &&
                candlingInterlock.isSynchronized() &&
                candlingInterlock.hasRequest() &&
                result.candlingRevision == candlingInterlock.revision() &&
                strcmp(result.candlingRequestId, candlingInterlock.requestId()) == 0 &&
                result.candlingInhibit == candlingInterlock.requestedInhibit();

            // A late response from an invalidated or superseded ACK attempt
            // must never re-authorize the heater output gate.
            if (matchesInFlight && result.success && matchesCurrentRequest) {
                candlingAcknowledgementPending = false;
                candlingAcknowledgementPostedThisBoot = true;
            } else if (matchesInFlight && matchesCurrentRequest) {
                candlingAcknowledgementPending = true;
                candlingAcknowledgementPostedThisBoot = false;
            }
        }
    }
}


void queuePendingAcknowledgements(unsigned long currentMillis) {
    if (acknowledgementQueue == nullptr) {
        return;
    }

    // Recover if an acknowledgement result was dropped from the result queue,
    // or if a newer interlock revision superseded the in-flight message.
    if (candlingAcknowledgementInFlight) {
        const bool inFlightIsStale =
            !candlingInterlock.isSynchronized() ||
            !candlingInterlock.hasRequest() ||
            candlingAcknowledgementInFlightGeneration !=
                candlingAcknowledgementGeneration ||
            candlingAcknowledgementInFlightRevision != candlingInterlock.revision() ||
            strcmp(
                candlingAcknowledgementInFlightRequestId,
                candlingInterlock.requestId()
            ) != 0;

        const bool resultTimedOut =
            currentMillis - lastCandlingAcknowledgementAttempt >=
            ACKNOWLEDGEMENT_RESULT_TIMEOUT_MS;

        if (inFlightIsStale || resultTimedOut) {
            candlingAcknowledgementInFlight = false;
            candlingAcknowledgementInFlightRequestId[0] = '\0';
            candlingAcknowledgementInFlightRevision = 0;
            candlingAcknowledgementInFlightGeneration = 0;
        }
    }

    ControllerAcknowledgementMessage message = {};
    bool hasMessage = false;

    if (
        controlAcknowledgementPending &&
        !controlAcknowledgementInFlight &&
        controlCommandReceived &&
        currentMillis - lastControlAcknowledgementAttempt >= 500UL
    ) {
        message.acknowledgeControl = true;
        message.controlVersion = controlVersion;
        strncpy(
            message.controlMode,
            getControllerOperatingModeName(),
            sizeof(message.controlMode) - 1
        );
        strncpy(
            message.manualCommand,
            manualHeaterCommandOn ? "on" : "off",
            sizeof(message.manualCommand) - 1
        );
        message.targetTemperatureC = activeTargetC;
        controlAcknowledgementInFlight = true;
        controlAcknowledgementInFlightVersion = controlVersion;
        lastControlAcknowledgementAttempt = currentMillis;
        hasMessage = true;
    }

    if (
        candlingAcknowledgementPending &&
        !candlingAcknowledgementInFlight &&
        candlingInterlock.isSynchronized() &&
        candlingInterlock.hasRequest() &&
        currentMillis - lastCandlingAcknowledgementAttempt >= 500UL
    ) {
        message.acknowledgeCandling = true;
        strncpy(
            message.candlingRequestId,
            candlingInterlock.requestId(),
            sizeof(message.candlingRequestId) - 1
        );
        message.candlingRevision = candlingInterlock.revision();
        message.candlingInhibit = candlingInterlock.requestedInhibit();
        message.heaterOutputCommandOff = !heaterOutputCommandOn;
        message.candlingAcknowledgementGeneration =
            candlingAcknowledgementGeneration;

        candlingAcknowledgementInFlight = true;
        strncpy(
            candlingAcknowledgementInFlightRequestId,
            message.candlingRequestId,
            sizeof(candlingAcknowledgementInFlightRequestId) - 1
        );
        candlingAcknowledgementInFlightRevision = message.candlingRevision;
        candlingAcknowledgementInFlightGeneration =
            message.candlingAcknowledgementGeneration;
        lastCandlingAcknowledgementAttempt = currentMillis;
        hasMessage = true;
    }

    if (hasMessage && xQueueSend(acknowledgementQueue, &message, 0) != pdPASS) {
        if (message.acknowledgeControl) {
            controlAcknowledgementInFlight = false;
        }
        if (message.acknowledgeCandling) {
            candlingAcknowledgementInFlight = false;
            candlingAcknowledgementInFlightRequestId[0] = '\0';
            candlingAcknowledgementInFlightRevision = 0;
            candlingAcknowledgementInFlightGeneration = 0;
        }
    }
}


bool initializeCommunicationTasks() {
    controllerResponseQueue = xQueueCreate(
        1,
        sizeof(ControllerResponseMessage)
    );
    telemetryQueue = xQueueCreate(1, sizeof(TelemetryMessage));
    acknowledgementQueue = xQueueCreate(
        4,
        sizeof(ControllerAcknowledgementMessage)
    );
    acknowledgementResultQueue = xQueueCreate(
        4,
        sizeof(AcknowledgementResultMessage)
    );

    if (
        controllerResponseQueue == nullptr ||
        telemetryQueue == nullptr ||
        acknowledgementQueue == nullptr ||
        acknowledgementResultQueue == nullptr
    ) {
        Serial.println("ERROR: Unable to allocate communication queues. Local thermostat remains active.");
        return false;
    }

    const BaseType_t communicationTaskCreated = xTaskCreate(
        controllerCommunicationTask,
        "controller_comm",
        12288,
        nullptr,
        1,
        nullptr
    );

    if (communicationTaskCreated != pdPASS) {
        Serial.println("ERROR: Unable to start the communication task. Local thermostat remains active.");
        return false;
    }

    Serial.println("Communication task started; all HTTP operations are isolated from local thermostat execution.");
    return true;
}

// ==========================================================
// SETUP
// ==========================================================

void setup() {
    // Initialize the active-LOW relay module to OFF before other startup
    // work. The build flag controls whether an ON command is ever permitted.
    digitalWrite(RELAY_GPIO, HIGH);
    pinMode(RELAY_GPIO, OUTPUT);
    writeBenchRelay(false);

    Serial.begin(115200);
    delay(1500);

    Serial.println();
    Serial.println("================================");
    Serial.println("SMARTHATCHML ESP32 CONTROLLER");
    Serial.print("Firmware Version: ");
    Serial.println(FIRMWARE_VERSION);
    Serial.print("Device ID: ");
    Serial.println(DEVICE_ID);
    Serial.println("Mode: DEVELOPMENT - LOCAL THERMOSTAT");
    Serial.println("Control: SHT45 + LOCAL THERMOSTAT + ASYNCHRONOUS COMMUNICATION");
    Serial.print("Command Poll Target: ");
    Serial.print(COMMAND_POLL_INTERVAL_MS);
    Serial.println(" ms");
    Serial.println("Initial Heater Mode: AUTOMATIC");
    Serial.println("Remote Dashboard Control: ENABLED WHEN WIFI IS AVAILABLE");
    Serial.println("Automatic thermostat demand is evaluated locally.");
    Serial.println("Heater output remains inhibited after boot until the current interlock revision is acknowledged by the Pi.");
    Serial.println("Manual command lease: 15 seconds; OFF re-arm required after startup, Wi-Fi loss, or expiry");
    Serial.println("Candling interlock: protocol v2; persistent latch; explicit revision-matched release required");
    Serial.println(
        RELAY_BENCH_ENABLED
            ? "GPIO26 relay module: BENCH TEST ONLY - NO LOAD"
            : "GPIO26 relay module output: DISABLED"
    );
    Serial.println("Actual heater feedback: UNKNOWN");

    Serial.print("Development target: ");
    Serial.print(HEATER_TARGET_TEMPERATURE_C, 2);
    Serial.println(" C");
    Serial.print("Thermostat hysteresis: ");
    Serial.print(HEATER_HYSTERESIS_C, 2);
    Serial.println(" C total band");
    Serial.print("Provisional software cutoff: ");
    Serial.print(HEATER_MAX_SAFE_TEMPERATURE_C, 2);
    Serial.println(" C");
    Serial.println("WARNING: Independent physical thermal protection is still required before heater activation.");
    Serial.println("================================");

    Wire.begin(SHT45_SDA, SHT45_SCL);
    lastSensorAttempt = millis();
    sht45Ready = initializeSHT45();
    lastSensorRead = millis() - SENSOR_INTERVAL_MS;

    initializeWiFi();
    lastTelemetryAttempt = millis() - TELEMETRY_INTERVAL_MS;
    lastCommandWarningLog = millis() - COMMAND_WARNING_LOG_INTERVAL_MS;
    lastCandlingAcknowledgementAttempt = millis() - 500UL;
    lastControlAcknowledgementAttempt = millis() - 500UL;

    initializeCommunicationTasks();
}


// ==========================================================
// MAIN LOOP - TIME-CRITICAL LOCAL CONTROL
// ==========================================================

void loop() {
    unsigned long currentMillis = millis();

    // Wi-Fi state changes invalidate Manual ON leases, but Automatic mode
    // deliberately continues to regulate locally while the network is down.
    maintainWiFiConnection();

    // Retry SHT45 initialization without blocking on network operations.
    if (
        !sht45Ready &&
        currentMillis - lastSensorAttempt >= SENSOR_RETRY_INTERVAL_MS
    ) {
        lastSensorAttempt = currentMillis;
        sht45Ready = initializeSHT45();

        if (sht45Ready) {
            lastSensorRead = currentMillis - SENSOR_INTERVAL_MS;
        }
    }

    // Periodic sensor acquisition.
    if (
        sht45Ready &&
        currentMillis - lastSensorRead >= SENSOR_INTERVAL_MS
    ) {
        lastSensorRead = currentMillis;
        readSHT45();
    }

    // Apply server responses only in this control-loop context. Network tasks
    // never directly modify thermostat state or relay GPIO.
    processAcknowledgementResults();
    processControllerResponses();

    // Run the local thermostat continuously, independent of Wi-Fi and HTTP.
    updateHeaterController(millis());
    queuePendingAcknowledgements(millis());

    // Snapshot telemetry in the control loop and hand it to the network task.
    if (currentMillis - lastTelemetryAttempt >= TELEMETRY_INTERVAL_MS) {
        lastTelemetryAttempt = currentMillis;
        const String payload = createTelemetryPayload();
        if (!queueTelemetryPayload(payload)) {
            Serial.println("WARNING: Unable to queue telemetry snapshot.");
        }
    }

    delay(10);
}
