#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <WiFiClient.h>
#include <HTTPClient.h>
#include <Adafruit_SHT4x.h>
#include <math.h>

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
// FIRMWARE VERSION 0.3.0
// SHT45 + WIFI + HTTP TELEMETRY
// ==========================================================

// FIRMWARE INFORMATION

const char* FIRMWARE_VERSION = "0.3.0";
const char* DEVICE_ID = "SMARTHATCH_ESP32_001";

const char* HEATER_STATE = "unknown";

// HARDWARE CONFIGURATION

#define SHT45_SDA 21
#define SHT45_SCL 22

// TIMING CONFIGURATION

const unsigned long SENSOR_INTERVAL_MS = 2000;
const unsigned long TELEMETRY_INTERVAL_MS = 5000;

const unsigned long WIFI_RETRY_INTERVAL_MS = 10000;
const unsigned long SENSOR_RETRY_INTERVAL_MS = 5000;
const unsigned long WIFI_CONNECT_TIMEOUT_MS = 15000;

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

    sensorStatus = "error";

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

        return false;
    }

    lastTemperature = temperature;

    lastHumidity = humidity;

    lastSampleValid = true;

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

    Serial.println("Functions: SHT45 + WIFI + HTTP");

    Serial.println("Heater Feedback: UNKNOWN");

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

    // Periodic HTTP telemetry.

    if (
        currentMillis - lastTelemetryAttempt >=
        TELEMETRY_INTERVAL_MS
    ) {

        lastTelemetryAttempt = currentMillis;

        sendTelemetry();
    }

    delay(10);
}