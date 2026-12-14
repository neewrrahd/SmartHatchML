#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <WiFiClient.h>
#include <HTTPClient.h>
#include <Adafruit_SHT4x.h>
#include <math.h>
#include <cstring>
#include <ArduinoJson.h>
#include "heater_controller.h"
#include "command_lease.h"
#include "candling_interlock.h"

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
// FIRMWARE VERSION 0.7.0-dev
// SHT45 + WIFI + HTTP TELEMETRY + HEATER SIMULATION
// ==========================================================

// FIRMWARE INFORMATION

const char* FIRMWARE_VERSION = "0.7.0-dev";
const char* DEVICE_ID = "SMARTHATCH_ESP32_001";

// ==========================================================
// HEATER CONTROL CONFIGURATION
// ==========================================================

// Thermostat evaluation remains enabled. Physical output defaults locked OFF.
const bool HEATER_SIMULATION_MODE = true;
// Direct active-LOW relay module.
// GPIO26 LOW = relay ON.
// GPIO26 HIGH = relay OFF.
// Bench test only: relay contacts must remain disconnected.

#ifndef SMARTHATCH_RELAY_BENCH_TEST
#define SMARTHATCH_RELAY_BENCH_TEST 0
#endif

const bool RELAY_BENCH_ENABLED = SMARTHATCH_RELAY_BENCH_TEST == 1;
const uint8_t RELAY_GPIO = 26;

void writeBenchRelay(bool on) {
    if (RELAY_BENCH_ENABLED) {
        digitalWrite(RELAY_GPIO, on ? LOW : HIGH);
    }
}

// Initial operating mode requested for development.
const bool HEATER_AUTOMATIC_MODE = true;

// Temporary simulation setpoint only.
// This is NOT the final validated incubation temperature.
// Change this value only for software simulation/testing.
const float HEATER_TARGET_TEMPERATURE_C = 37.50f;

// Total hysteresis width: 0.50 C.
// The control band is split evenly around the target:
// ON at/below target - 0.25 C; OFF at/above target + 0.25 C.
const float HEATER_HYSTERESIS_C = 0.50f;

// A valid SHT45 sample must be refreshed within three sensor intervals.
const unsigned long SENSOR_STALE_TIMEOUT_MS = 6000UL;

// Independent maximum safe temperature has not yet been approved.
// Zero deliberately disables this additional cutoff in simulation.
// A validated limit MUST be configured before physical relay operation.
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
    HEATER_SIMULATION_MODE,
    HEATER_AUTOMATIC_MODE
};

// Simulation-only controller state.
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

bool simulatedHeaterCommandOn = false;

// Independent candling inhibit. This gates the heater output request without
// changing the thermostat's internal demand, operating mode, or setpoint.
SmartHatch::CandlingInterlock candlingInterlock;
bool candlingAcknowledgementPending = false;
bool heaterOutputCommandOn = false;

// The Raspberry Pi renews this lease while it is actively coordinating a
// candling operation. If polling stops, the local inhibit expires.
const uint32_t CANDLING_INTERLOCK_LEASE_MS = 95000UL;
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
const unsigned long WIFI_CONNECT_TIMEOUT_MS = 15000;

const unsigned long HEATER_STATUS_LOG_INTERVAL_MS = 10000UL;

// Controller command polling renews this short communication lease.
// Wi-Fi loss or lease expiry invalidates it. A persisted Manual ON command
// cannot re-arm an invalidated lease: Manual OFF (or Automatic mode) must be
// accepted before Manual ON can be enabled again.
const unsigned long MANUAL_CONTROL_LEASE_MS = 15000UL;

// Starts invalidated so a persisted Manual ON command cannot energize the
// relay immediately after an ESP32 restart.
SmartHatch::ManualCommandLease manualCommandLease;

const uint16_t HTTP_TIMEOUT_MS = 4000;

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
unsigned long lastCommandPollAttempt = 0;
unsigned long lastCommandWarningLog = 0;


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

    Serial.println("INITIALIZING WIFI");

    Serial.print("Target Network: ");
    Serial.println(WIFI_SSID);

    WiFi.mode(WIFI_STA);

    WiFi.setHostname("smarthatch-esp32");

    WiFi.setAutoReconnect(true);

    WiFi.begin(
        WIFI_SSID,
        WIFI_PASSWORD
    );

    Serial.print("Connecting");

    unsigned long startTime = millis();

    while (
        WiFi.status() != WL_CONNECTED &&
        millis() - startTime < WIFI_CONNECT_TIMEOUT_MS
    ) {

        Serial.print(".");

        delay(500);
    }

    Serial.println();

    if (WiFi.status() == WL_CONNECTED) {

        wifiWasConnected = true;

        printWiFiInformation();

    } else {

        wifiWasConnected = false;

        Serial.println("WiFi connection timed out.");

        Serial.println("Sensor monitoring continues.");

        Serial.println("Automatic WiFi retry enabled.");
    }

    lastWiFiAttempt = millis();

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


bool applyCandlingInterlockFromDocument(
    StaticJsonDocument<2048>& document,
    bool* acknowledgementRequired = nullptr
) {
    if (acknowledgementRequired != nullptr) {
        *acknowledgementRequired = false;
    }

    JsonObject interlock = document["candling_interlock"].as<JsonObject>();
    if (interlock.isNull()) {
        return false;
    }

    const char* requestId = interlock["request_id"] | "";
    if (requestId == nullptr || requestId[0] == '\0') {
        return false;
    }

    if (!interlock["inhibit"].is<bool>()) {
        Serial.println("Rejected candling interlock without a Boolean inhibit state.");
        return false;
    }

    const bool inhibit = interlock["inhibit"].as<bool>();
    const uint32_t leaseMs = interlock["lease_ms"] | CANDLING_INTERLOCK_LEASE_MS;
    bool stateChanged = false;

    if (!candlingInterlock.applyCommand(
            requestId,
            inhibit,
            static_cast<uint32_t>(millis()),
            leaseMs,
            &stateChanged
        )) {
        Serial.println("Rejected invalid candling interlock request or lease.");
        return false;
    }

    const bool serverAcknowledged = interlock["acknowledged"] | false;
    const char* acknowledgedRequestId =
        interlock["acknowledged_request_id"] | "";
    const bool acknowledgedInhibit =
        interlock["acknowledged_inhibit"] | false;
    const char* acknowledgedDeviceId =
        interlock["acknowledged_device_id"] | "";

    const bool acknowledgementMatches =
        serverAcknowledged &&
        acknowledgedRequestId != nullptr &&
        std::strcmp(acknowledgedRequestId, requestId) == 0 &&
        acknowledgedInhibit == inhibit &&
        acknowledgedDeviceId != nullptr &&
        std::strcmp(acknowledgedDeviceId, DEVICE_ID) == 0;

    if (stateChanged || !acknowledgementMatches) {
        candlingAcknowledgementPending = true;
    }

    if (acknowledgementRequired != nullptr) {
        *acknowledgementRequired = candlingAcknowledgementPending;
    }

    if (stateChanged) {
        Serial.println();
        Serial.println("========== CANDLING HEATER INTERLOCK ==========");
        Serial.print("Request ID: ");
        Serial.println(requestId);
        Serial.print("Heater inhibit: ");
        Serial.println(inhibit ? "ACTIVE" : "RELEASED");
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

    if (changed) simulatedHeaterCommandOn = false;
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
// HEATER CONTROL - SIMULATION ONLY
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


void printHeaterSimulationStatus(unsigned long currentMillis) {

    if (
        currentMillis - lastHeaterStatusLog <
        HEATER_STATUS_LOG_INTERVAL_MS
    ) {
        return;
    }

    lastHeaterStatusLog = currentMillis;

    Serial.println();
    Serial.println("================================");
    Serial.println("HEATER CONTROL - SIMULATION");

    Serial.print("Requested Operating Mode: ");
    Serial.println(getControllerOperatingModeName());

    if (controllerOperatingMode == ControllerOperatingMode::Manual) {

        if (manualCommandLease.isValid(
                static_cast<uint32_t>(currentMillis),
                static_cast<uint32_t>(MANUAL_CONTROL_LEASE_MS)
            )) {
            Serial.println("Manual Command Lease: VALID");
        } else {
            Serial.println(
                "Manual Command Lease: INVALIDATED / EXPIRED - FAIL-SAFE OFF"
            );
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
    Serial.println(" C (total band)");

    Serial.print("Heating ON threshold: ");
    Serial.print(getHeaterLowerThresholdC(), 2);
    Serial.println(" C or lower");

    Serial.print("Heating OFF threshold: ");
    Serial.print(getHeaterUpperThresholdC(), 2);
    Serial.println(" C or higher");

    if (lastSampleValid && strcmp(sensorStatus, "ok") == 0) {
        Serial.print("Current Temperature: ");
        Serial.print(lastTemperature, 2);
        Serial.println(" C");
    } else {
        Serial.println("Current Temperature: INVALID / UNAVAILABLE");
    }

    Serial.print("Simulated Heater Request: ");
    Serial.println(
        simulatedHeaterCommandOn
        ? "ON"
        : "OFF"
    );

    Serial.println(RELAY_BENCH_ENABLED ? "Physical Relay Output: BENCH ONLY (NO LOAD)" : "Physical Relay Output: DISABLED");
    Serial.print("Candling Heater Inhibit: ");
    Serial.println(candlingInterlock.isActive(currentMillis) ? "ACTIVE" : "INACTIVE");
    Serial.println("Actual Heater Feedback: UNKNOWN");

    if (HEATER_MAX_SAFE_TEMPERATURE_C <= 0.0f) {
        Serial.println(
            "WARNING: Maximum safe temperature cutoff is not configured."
        );
    }

    Serial.println("================================");
}


void updateHeaterController(unsigned long currentMillis) {

    bool manualLeaseValid = true;

    if (controllerOperatingMode == ControllerOperatingMode::Manual) {

        manualLeaseValid = manualCommandLease.isValid(
            static_cast<uint32_t>(currentMillis),
            static_cast<uint32_t>(MANUAL_CONTROL_LEASE_MS)
        );

        if (!manualLeaseValid && !manualLeaseWarningLogged) {

            Serial.println();
            Serial.println(
                "WARNING: Manual control lease expired or was invalidated. "
                "Simulated heater request forced OFF."
            );

            manualLeaseWarningLogged = true;
        }
    }

    SmartHatch::HeaterConfig activeConfig = HEATER_CONFIG;
    activeConfig.targetTemperatureC = activeTargetC;

    activeConfig.automaticMode =
        controllerOperatingMode == ControllerOperatingMode::Automatic;

    SmartHatch::HeaterInput input = {
        lastTemperature,
        hasFreshValidSensorReading(currentMillis),
        simulatedHeaterCommandOn,
        controllerOperatingMode == ControllerOperatingMode::Manual &&
            manualLeaseValid,
        manualHeaterCommandOn
    };

    SmartHatch::HeaterResult result =
        SmartHatch::evaluateHeater(
            activeConfig,
            input
        );

    bool commandChanged =
        result.commandOn != simulatedHeaterCommandOn;

    const char* nextStatus =
        SmartHatch::getStatusName(result.status);

    bool statusChanged =
        strcmp(nextStatus, heaterControlStatus) != 0;

    simulatedHeaterCommandOn = result.commandOn;
    heaterControlStatus = nextStatus;
    // Bench output requires a valid current server command in BOTH modes.
    const bool freshCommand =
        manualCommandLease.isValid(
            static_cast<uint32_t>(currentMillis),
            static_cast<uint32_t>(MANUAL_CONTROL_LEASE_MS)
        ) &&
        WiFi.status() == WL_CONNECTED;
    const bool candlingInhibitActive = candlingInterlock.isActive(
        static_cast<uint32_t>(currentMillis)
    );
    const bool benchRequest = RELAY_BENCH_ENABLED && result.commandOn && freshCommand &&
                              hasFreshValidSensorReading(currentMillis) &&
                              !candlingInhibitActive;
    heaterOutputCommandOn = benchRequest;
    writeBenchRelay(benchRequest);
    static bool previousBenchRequest = false;
    if (benchRequest != previousBenchRequest) {
        Serial.print("GPIO26 bench output command: ");
        Serial.println(benchRequest ? "LOW / relay requested ON" : "HIGH / relay requested OFF");
        previousBenchRequest = benchRequest;
    }

    if (commandChanged || statusChanged) {

        Serial.println();
        Serial.println("========== HEATER CONTROL UPDATE ==========");

        Serial.print("Operating Mode: ");
        Serial.println(getControllerOperatingModeName());

        Serial.print("Control Status: ");
        Serial.println(heaterControlStatus);

        Serial.print("Simulated Heater Request: ");

        Serial.println(
            simulatedHeaterCommandOn ? "ON" : "OFF"
        );

        Serial.println(RELAY_BENCH_ENABLED ? "Physical Relay: BENCH ONLY (NO LOAD)" : "Physical Relay: DISABLED");
        Serial.println("Actual Heater Feedback: UNKNOWN");

        Serial.println("===========================================");
    }

    printHeaterSimulationStatus(currentMillis);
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

    // The API field represents actual physical heater feedback.
    // Keep it "unknown" during simulation; never report the simulated
    // command as if a real relay or heater had switched.
    payload += "\"heater_command\":\"";
    payload += simulatedHeaterCommandOn ? "on" : "off";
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
// SEND TELEMETRY TO RASPBERRY PI
// ==========================================================

bool sendTelemetry() {

    if (WiFi.status() != WL_CONNECTED) {

        Serial.println(
            "Telemetry skipped: WiFi unavailable. Will retry."
        );

        return false;
    }

    if (
        strlen(CONTROLLER_API_TOKEN) != 64 ||
        strlen(CONTROLLER_API_URL) == 0
    ) {

        Serial.println(
            "ERROR: Controller API configuration is invalid."
        );

        return false;
    }

    WiFiClient client;

    HTTPClient http;

    http.setConnectTimeout(HTTP_TIMEOUT_MS);

    http.setTimeout(HTTP_TIMEOUT_MS);

    Serial.println();

    Serial.println("================================");

    Serial.println("SENDING CONTROLLER TELEMETRY");

    Serial.print("Endpoint: ");
    Serial.println(CONTROLLER_API_URL);

    if (!http.begin(client, CONTROLLER_API_URL)) {

        Serial.println("ERROR: HTTP initialization failed.");

        return false;
    }

    http.addHeader(
        "Content-Type",
        "application/json"
    );

    http.addHeader(
        "Authorization",
        String("Bearer ") + CONTROLLER_API_TOKEN
    );

    String payload = createTelemetryPayload();

    int httpCode = http.POST(payload);

    bool success = false;

    if (httpCode > 0) {

        Serial.print("HTTP Response: ");

        Serial.println(httpCode);

        String response = http.getString();

        if (response.length() > 0) {

            Serial.println("Server Response:");

            Serial.println(response);
        }

        if (httpCode == 201) {

            if (response.length() > 0) {
                applyControlCommandFromResponse(response);
            }

            Serial.println(
                "SUCCESS: Telemetry saved to Raspberry Pi."
            );

            success = true;

        } else {

            Serial.println(
                "WARNING: Server did not accept telemetry."
            );
        }

    } else {

        Serial.print("HTTP request failed: ");

        Serial.println(
            http.errorToString(httpCode)
        );

        Serial.println(
            "Latest reading will be retried."
        );
    }

    http.end();

    Serial.println("================================");

    return success;
}


// ==========================================================
// INDEPENDENT DASHBOARD COMMAND POLLING
// ==========================================================

void logCommandCommunicationWarning(const String& message) {

    unsigned long currentMillis = millis();

    if (
        currentMillis - lastCommandWarningLog >=
        COMMAND_WARNING_LOG_INTERVAL_MS
    ) {
        lastCommandWarningLog = currentMillis;
        Serial.print("WARNING: ");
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


bool sendControllerCommandAcknowledgement() {

    if (WiFi.status() != WL_CONNECTED) {
        return false;
    }

    String commandUrl = getControllerCommandUrl();

    if (commandUrl.length() == 0) {
        logCommandCommunicationWarning(
            "Telemetry URL must end with /telemetry to derive command URL."
        );
        return false;
    }

    String acknowledgementUrl = commandUrl + "/ack";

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
    payload += String(controlVersion);
    payload += ",\"control_mode\":\"";
    payload += getControllerOperatingModeName();
    payload += "\",\"manual_command\":\"";
    payload += manualHeaterCommandOn ? "on" : "off";
    payload += "\",\"target_temperature_c\":";
    payload += String(activeTargetC, 1);
    payload += "}";

    int httpCode = http.POST(payload);

    // The API returns HTTP 200 only after a matching acknowledgement
    // has been committed. Avoid parsing the larger diagnostic response.
    bool acknowledged = (httpCode == 200);

    if (acknowledged) {
        Serial.print("Dashboard command acknowledged. Version: ");
        Serial.println(controlVersion);
    } else if (httpCode > 0) {
        logCommandCommunicationWarning(
            String("Command acknowledgement not accepted. HTTP: ") +
            String(httpCode)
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


bool sendCandlingInterlockAcknowledgement() {

    if (!candlingAcknowledgementPending || !candlingInterlock.hasRequest()) {
        return true;
    }

    if (WiFi.status() != WL_CONNECTED) {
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

    const bool inhibit = candlingInterlock.isActive(
        static_cast<uint32_t>(millis())
    );

    String payload;
    payload.reserve(256);
    payload += "{\"device_id\":\"";
    payload += DEVICE_ID;
    payload += "\",\"request_id\":\"";
    payload += candlingInterlock.requestId();
    payload += "\",\"inhibit\":";
    payload += inhibit ? "true" : "false";
    payload += ",\"heater_output_command_off\":";
    payload += heaterOutputCommandOn ? "false" : "true";
    payload += "}";

    const int httpCode = http.POST(payload);
    const bool acknowledged = (httpCode == 200);

    if (acknowledged) {
        candlingAcknowledgementPending = false;
        Serial.print("Candling interlock acknowledged by Raspberry Pi. State: ");
        Serial.println(inhibit ? "INHIBITED" : "RELEASED");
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


bool pollControllerCommand() {

    if (WiFi.status() != WL_CONNECTED) {
        return false;
    }

    if (
        strlen(CONTROLLER_API_TOKEN) != 64 ||
        strlen(CONTROLLER_API_URL) == 0
    ) {
        return false;
    }

    String commandUrl = getControllerCommandUrl();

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

    int httpCode = http.GET();
    bool commandAccepted = false;
    bool acknowledgementRequired = false;
    bool candlingAcknowledgementRequired = false;

    if (httpCode == 200) {

        String response = http.getString();

        commandAccepted = applyControlCommandFromResponse(
            response,
            &acknowledgementRequired,
            &candlingAcknowledgementRequired
        );

        if (commandAccepted || candlingAcknowledgementRequired) {
            // Apply both the thermostat update and any heater-output inhibit
            // before acknowledging either command to the Raspberry Pi.
            updateHeaterController(millis());
        }

    } else if (httpCode > 0) {

        logCommandCommunicationWarning(
            String("Command polling HTTP response: ") + String(httpCode)
        );

    } else {

        logCommandCommunicationWarning(
            String("Command polling request failed: ") +
            http.errorToString(httpCode)
        );
    }

    // Release the GET connection before opening the acknowledgement request.
    http.end();

    if (commandAccepted && acknowledgementRequired) {
        sendControllerCommandAcknowledgement();
    }

    if (candlingAcknowledgementRequired || candlingAcknowledgementPending) {
        sendCandlingInterlockAcknowledgement();
    }

    return commandAccepted;
}

// ==========================================================
// SETUP
// ==========================================================

void setup() {

    if (RELAY_BENCH_ENABLED) {
        digitalWrite(RELAY_GPIO, HIGH);
        pinMode(RELAY_GPIO, OUTPUT);
        writeBenchRelay(false);
    }
    Serial.begin(115200);

    delay(1500);

    Serial.println();

    Serial.println("================================");

    Serial.println("SMARTHATCHML ESP32 CONTROLLER");

    Serial.print("Firmware Version: ");
    Serial.println(FIRMWARE_VERSION);

    Serial.print("Device ID: ");
    Serial.println(DEVICE_ID);

    Serial.println("Mode: DEVELOPMENT");

    Serial.println(
        "Functions: SHT45 + WIFI + TELEMETRY + INDEPENDENT COMMAND POLLING"
    );

    Serial.print("Command Poll Target: ");
    Serial.print(COMMAND_POLL_INTERVAL_MS);
    Serial.println(" ms");

    Serial.println("Initial Heater Mode: AUTOMATIC");
    Serial.println("Remote Dashboard Control: ENABLED");
    Serial.println("Heater Simulation: ENABLED");
    Serial.println("Manual Command Lease: 15 seconds; OFF re-arm required after startup, Wi-Fi loss, or expiry");
    Serial.println("Candling Interlock Lease: 95 seconds; independently expires if polling stops");
    Serial.println(RELAY_BENCH_ENABLED ? "Physical Relay Output: BENCH ONLY (NO LOAD)" : "Physical Relay Output: DISABLED");
    Serial.print("Candling Heater Inhibit: ");
    Serial.println(candlingInterlock.isActive(millis()) ? "ACTIVE" : "INACTIVE");
    Serial.println("Actual Heater Feedback: UNKNOWN");

    Serial.print("Temporary Simulation Target: ");
    Serial.print(HEATER_TARGET_TEMPERATURE_C, 2);
    Serial.println(" C");

    Serial.print("Simulation Hysteresis: ");
    Serial.print(HEATER_HYSTERESIS_C, 2);
    Serial.println(" C total band");

    Serial.print("Maximum Temperature Cutoff: ");
    Serial.print(HEATER_MAX_SAFE_TEMPERATURE_C, 2);
    Serial.println(" C (provisional development limit)");

    if (HEATER_MAX_SAFE_TEMPERATURE_C <= 0.0f) {
        Serial.println(
            "WARNING: Maximum safe temperature cutoff is NOT configured."
        );
        Serial.println(
            "Physical relay operation is prohibited until safety limits are validated."
        );
    }

    Serial.println("================================");

    Wire.begin(
        SHT45_SDA,
        SHT45_SCL
    );

    lastSensorAttempt = millis();

    sht45Ready = initializeSHT45();

    initializeWiFi();

    lastSensorAttempt = millis();

    lastSensorRead = millis() - SENSOR_INTERVAL_MS;

    lastTelemetryAttempt = millis() - TELEMETRY_INTERVAL_MS;
    lastCommandPollAttempt = millis() - COMMAND_POLL_INTERVAL_MS;
    lastCommandWarningLog = millis() - COMMAND_WARNING_LOG_INTERVAL_MS;
}


// ==========================================================
// MAIN LOOP
// ==========================================================

void loop() {

    unsigned long currentMillis = millis();

    // Maintain WiFi connection; remove bench output immediately on disconnect.
    if (WiFi.status() != WL_CONNECTED) {
        writeBenchRelay(false);
        heaterOutputCommandOn = false;
    }
    maintainWiFiConnection();

    // Retry SHT45 initialization.

    if (
        !sht45Ready &&
        currentMillis - lastSensorAttempt >=
        SENSOR_RETRY_INTERVAL_MS
    ) {

        lastSensorAttempt = currentMillis;

        sht45Ready = initializeSHT45();

        if (sht45Ready) {

            lastSensorRead =
                currentMillis - SENSOR_INTERVAL_MS;
        }
    }

    // Periodic sensor acquisition.

    if (
        sht45Ready &&
        currentMillis - lastSensorRead >=
        SENSOR_INTERVAL_MS
    ) {

        lastSensorRead = currentMillis;

        readSHT45();
    }

    // Update local heater logic independently of Wi-Fi availability.
    // Default build calculates a simulated request; optional output is bench-only.
    updateHeaterController(millis());

    // Poll dashboard commands independently of the 5-second telemetry cycle.
    // HTTP timeouts are deliberately short so sensor/control work can resume.
    if (
        currentMillis - lastCommandPollAttempt >=
        COMMAND_POLL_INTERVAL_MS
    ) {

        lastCommandPollAttempt = currentMillis;
        pollControllerCommand();

        // Re-evaluate immediately after the network request returns.
        updateHeaterController(millis());
    }

    // Periodic HTTP telemetry.

    if (
        currentMillis - lastTelemetryAttempt >=
        TELEMETRY_INTERVAL_MS
    ) {

        lastTelemetryAttempt = currentMillis;

        sendTelemetry();

        // Re-check sensor freshness after the potentially blocking
        // HTTP request. The heater simulation remains local to the ESP32.
        updateHeaterController(millis());
    }

    delay(10);
}