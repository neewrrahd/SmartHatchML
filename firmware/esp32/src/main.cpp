#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <Adafruit_SHT4x.h>
#include <math.h>

#include "secrets.h"

// ==========================================================
// SMARTHATCHML ESP32 CONTROLLER
// FIRMWARE VERSION 0.2.0
// WIFI + SHT45 ENVIRONMENT MONITORING
// ==========================================================

// ==========================================================
// FIRMWARE INFORMATION
// ==========================================================

const char* FIRMWARE_VERSION = "0.2.0";
const char* DEVICE_ID = "SMARTHATCH_ESP32_001";

// ==========================================================
// HARDWARE CONFIGURATION
// ==========================================================

#define SHT45_SDA 21
#define SHT45_SCL 22

// ==========================================================
// TIMING CONFIGURATION
// ==========================================================

const unsigned long SENSOR_INTERVAL_MS = 2000;
const unsigned long WIFI_RETRY_INTERVAL_MS = 10000;
const unsigned long SENSOR_RETRY_INTERVAL_MS = 5000;
const unsigned long WIFI_CONNECT_TIMEOUT_MS = 15000;

// ==========================================================
// HARDWARE OBJECTS
// ==========================================================

Adafruit_SHT4x sht4;

// ==========================================================
// SYSTEM VARIABLES
// ==========================================================

bool sht45Ready = false;
bool wifiWasConnected = false;

unsigned long lastSensorRead = 0;
unsigned long lastSensorAttempt = 0;
unsigned long lastWiFiAttempt = 0;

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

        Serial.println("Sensor monitoring will continue.");

        Serial.println("Automatic WiFi retry enabled.");
    }

    lastWiFiAttempt = millis();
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

void readSHT45() {

    sensors_event_t humidityEvent;
    sensors_event_t temperatureEvent;

    if (
        !sht4.getEvent(
            &humidityEvent,
            &temperatureEvent
        )
    ) {

        Serial.println("ERROR: SHT45 measurement failed.");

        return;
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

        return;
    }

    Serial.println();
    Serial.println("================================");

    Serial.println("SMARTHATCH ENVIRONMENT DATA");

    Serial.print("Temperature: ");
    Serial.print(temperature, 2);
    Serial.println(" C");

    Serial.print("Humidity: ");
    Serial.print(humidity, 2);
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

    Serial.println("Functions: WIFI + SHT45");

    Serial.println("================================");

    // Initialize I2C

    Wire.begin(
        SHT45_SDA,
        SHT45_SCL
    );

    // Initialize SHT45

    lastSensorAttempt = millis();

    sht45Ready = initializeSHT45();

    // Initialize WiFi

    initializeWiFi();
}

// ==========================================================
// MAIN LOOP
// ==========================================================

void loop() {

    unsigned long currentMillis = millis();

    // Maintain WiFi connection

    maintainWiFiConnection();

    // Retry sensor initialization if necessary

    if (
        !sht45Ready &&
        currentMillis - lastSensorAttempt >=
        SENSOR_RETRY_INTERVAL_MS
    ) {

        lastSensorAttempt = currentMillis;

        sht45Ready = initializeSHT45();
    }

    // Periodic sensor readings

    if (
        sht45Ready &&
        currentMillis - lastSensorRead >=
        SENSOR_INTERVAL_MS
    ) {

        lastSensorRead = currentMillis;

        readSHT45();
    }

    delay(10);
}
