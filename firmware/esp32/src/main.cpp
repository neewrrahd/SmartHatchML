#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <WiFiClient.h>
#include <HTTPClient.h>
#include <Adafruit_SHT4x.h>
#include <math.h>
#include "heater_controller.h"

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
// FIRMWARE VERSION 0.4.0-dev
// SHT45 + WIFI + HTTP TELEMETRY + HEATER SIMULATION
// ==========================================================

// FIRMWARE INFORMATION

const char* FIRMWARE_VERSION = "0.4.0-dev";
const char* DEVICE_ID = "SMARTHATCH_ESP32_001";

// ==========================================================
// HEATER CONTROL CONFIGURATION
// ==========================================================

// Simulation is deliberately locked ON for this development build.
// No relay GPIO is configured or written by this firmware.
const bool HEATER_SIMULATION_MODE = true;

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
const float HEATER_MAX_SAFE_TEMPERATURE_C = 38.0f;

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
bool simulatedHeaterCommandOn = false;
const char* heaterControlStatus = "initializing";
unsigned long lastSuccessfulSampleMillis = 0;
unsigned long lastHeaterStatusLog = 0;

// HARDWARE CONFIGURATION

#define SHT45_SDA 21
#define SHT45_SCL 22

// TIMING CONFIGURATION

const unsigned long SENSOR_INTERVAL_MS = 2000;
const unsigned long TELEMETRY_INTERVAL_MS = 5000;

const unsigned long WIFI_RETRY_INTERVAL_MS = 10000;
const unsigned long SENSOR_RETRY_INTERVAL_MS = 5000;
const unsigned long WIFI_CONNECT_TIMEOUT_MS = 15000;

const unsigned long HEATER_STATUS_LOG_INTERVAL_MS = 10000UL;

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
// HEATER CONTROL - SIMULATION ONLY
// ==========================================================

float getHeaterLowerThresholdC() {
    return SmartHatch::getLowerThreshold(HEATER_CONFIG);
}

float getHeaterUpperThresholdC() {
    return SmartHatch::getUpperThreshold(HEATER_CONFIG);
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

    Serial.println(
        HEATER_AUTOMATIC_MODE
        ? "Operating Mode: AUTOMATIC"
        : "Operating Mode: DISABLED"
    );

    Serial.print("Control Status: ");
    Serial.println(heaterControlStatus);

    Serial.print("Target Temperature: ");
    Serial.print(HEATER_TARGET_TEMPERATURE_C, 2);
    Serial.println(" C (temporary test value)");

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

    Serial.println("Physical Relay Output: DISABLED");
    Serial.println("Actual Heater Feedback: UNKNOWN");

    if (HEATER_MAX_SAFE_TEMPERATURE_C <= 0.0f) {
        Serial.println(
            "WARNING: Maximum safe temperature cutoff is not configured."
        );
    }

    Serial.println("================================");
}


void updateHeaterController(unsigned long currentMillis) {

    SmartHatch::HeaterInput input = {
        lastTemperature,
        hasFreshValidSensorReading(currentMillis),
        simulatedHeaterCommandOn
    };

    SmartHatch::HeaterResult result =
        SmartHatch::evaluateHeater(
            HEATER_CONFIG,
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

    if (commandChanged || statusChanged) {

        Serial.println();
        Serial.println("========== HEATER CONTROL UPDATE ==========");

        Serial.print("Control Status: ");
        Serial.println(heaterControlStatus);

        Serial.print("Simulated Heater Request: ");

        Serial.println(
            simulatedHeaterCommandOn ? "ON" : "OFF"
        );

        Serial.println("Physical Relay: DISABLED");

        Serial.println("===========================================");
    }

    printHeaterSimulationStatus(currentMillis);
}


// ==========================================================
// CREATE TELEMETRY JSON
// ==========================================================

String createTelemetryPayload() {

    String payload;

    payload.reserve(256);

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
// SETUP
// ==========================================================

void setup() {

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

    Serial.println("Functions: SHT45 + WIFI + HTTP + HEATER SIMULATION");

    Serial.println("Heater Mode: AUTOMATIC");
    Serial.println("Heater Simulation: ENABLED");
    Serial.println("Physical Relay Output: DISABLED");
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
}


// ==========================================================
// MAIN LOOP
// ==========================================================

void loop() {

    unsigned long currentMillis = millis();

    // Maintain WiFi connection.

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
    // This build only calculates a simulated request; it never drives GPIO.
    updateHeaterController(millis());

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