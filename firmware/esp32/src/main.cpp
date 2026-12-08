#include <Arduino.h>
#include <WiFi.h>
#include <WiFiMulti.h>
#include <HTTPClient.h>

#include "secrets.h"


// =====================================================
// SmartHatch ESP32
// Dual Wi-Fi + Raspberry Pi API Test
// =====================================================


// =====================
// Wi-Fi Manager
// =====================

WiFiMulti wifiMulti;


// =====================
// Simulated Data
// =====================

float testTemperature = 37.6;
float testHumidity = 60.0;

String testHeater = "OFF";
String testFan = "OFF";


// =====================
// Timing
// =====================

const unsigned long SEND_INTERVAL = 5000;

unsigned long lastSend = 0;


// =====================================================
// Get Raspberry Pi API Address
// =====================================================

String getServerURL() {

    String currentSSID = WiFi.SSID();

    // ---------------------
    // Home Wi-Fi
    // ---------------------

    if (currentSSID == HOME_WIFI_SSID) {

        return
            "http://" +
            String(HOME_PI_IP) +
            ":5000/api/environment";
    }


    // ---------------------
    // Phone Hotspot
    // ---------------------

    if (currentSSID == HOTSPOT_WIFI_SSID) {

        // Hotspot Pi IP has not been configured yet

        if (
            String(HOTSPOT_PI_IP) ==
            "NOT_SET"
        ) {

            return "";
        }

        return
            "http://" +
            String(HOTSPOT_PI_IP) +
            ":5000/api/environment";
    }


    // Unknown network

    return "";
}


// =====================================================
// Print Connection Information
// =====================================================

void printConnectionInfo() {

    Serial.println();
    Serial.println("==============================");

    Serial.println("Wi-Fi connected!");

    Serial.print("Network: ");
    Serial.println(WiFi.SSID());

    Serial.print("ESP32 IP: ");
    Serial.println(WiFi.localIP());

    Serial.print("Signal Strength: ");
    Serial.print(WiFi.RSSI());
    Serial.println(" dBm");


    String serverURL =
        getServerURL();


    if (serverURL.length() > 0) {

        Serial.print("Raspberry Pi API: ");
        Serial.println(serverURL);

    } else {

        Serial.println(
            "Raspberry Pi IP not configured for this network."
        );
    }

    Serial.println("==============================");
}


// =====================================================
// Connect to Saved Wi-Fi Networks
// =====================================================

void connectWiFi() {

    Serial.println();
    Serial.println(
        "Looking for saved Wi-Fi networks..."
    );


    WiFi.mode(WIFI_STA);


    // Add Home Wi-Fi

    wifiMulti.addAP(
        HOME_WIFI_SSID,
        HOME_WIFI_PASSWORD
    );


    // Add Phone Hotspot

    wifiMulti.addAP(
        HOTSPOT_WIFI_SSID,
        HOTSPOT_WIFI_PASSWORD
    );


    Serial.println(
        "Home Wi-Fi and hotspot loaded."
    );


    while (
        wifiMulti.run() != WL_CONNECTED
    ) {

        Serial.print(".");

        delay(500);
    }


    printConnectionInfo();
}


// =====================================================
// Send Test Data to Raspberry Pi
// =====================================================

void sendTestData() {

    if (
        WiFi.status() != WL_CONNECTED
    ) {

        Serial.println(
            "Wi-Fi disconnected."
        );

        return;
    }


    String serverURL =
        getServerURL();


    // No Raspberry Pi address available

    if (
        serverURL.length() == 0
    ) {

        Serial.println();
        Serial.println(
            "Connected to hotspot,"
        );

        Serial.println(
            "but HOTSPOT_PI_IP is not configured yet."
        );

        return;
    }


    WiFiClient client;
    HTTPClient http;


    if (
        !http.begin(
            client,
            serverURL
        )
    ) {

        Serial.println(
            "Failed to initialize HTTP connection."
        );

        return;
    }


    http.addHeader(
        "Content-Type",
        "application/json"
    );


    // =====================
    // Build JSON
    // =====================

    String jsonData = "{";

    jsonData +=
        "\"temperature\":" +
        String(testTemperature, 1) +
        ",";

    jsonData +=
        "\"humidity\":" +
        String(testHumidity, 1) +
        ",";

    jsonData +=
        "\"heater\":\"" +
        testHeater +
        "\",";

    jsonData +=
        "\"fan\":\"" +
        testFan +
        "\"";

    jsonData += "}";


    // =====================
    // Send
    // =====================

    Serial.println();
    Serial.println("==============================");

    Serial.print("Connected Network: ");
    Serial.println(WiFi.SSID());

    Serial.print("Sending to: ");
    Serial.println(serverURL);

    Serial.println(
        "Sending data to Raspberry Pi:"
    );

    Serial.println(jsonData);


    int responseCode =
        http.POST(jsonData);


    Serial.print(
        "HTTP Response Code: "
    );

    Serial.println(
        responseCode
    );


    // =====================
    // Read Pi Response
    // =====================

    if (
        responseCode > 0
    ) {

        String response =
            http.getString();

        Serial.println(
            "Raspberry Pi Response:"
        );

        Serial.println(response);

    } else {

        Serial.print(
            "POST failed: "
        );

        Serial.println(
            HTTPClient::errorToString(
                responseCode
            )
        );
    }


    Serial.println(
        "=============================="
    );


    http.end();
}


// =====================================================
// Setup
// =====================================================

void setup() {

    Serial.begin(115200);

    delay(1000);


    Serial.println();
    Serial.println(
        "SmartHatch ESP32 Dual Wi-Fi Test"
    );

    Serial.println(
        "No sensors connected."
    );

    Serial.println(
        "Using simulated data."
    );


    connectWiFi();
}


// =====================================================
// Main Loop
// =====================================================

void loop() {

    unsigned long now =
        millis();


    // =================================================
    // Maintain Wi-Fi Connection
    // =================================================

    if (
        wifiMulti.run() != WL_CONNECTED
    ) {

        Serial.println(
            "No saved network currently available."
        );

        delay(1000);

        return;
    }


    // =================================================
    // Detect Network Changes
    // =================================================

    static String previousSSID = "";


    String currentSSID =
        WiFi.SSID();


    if (
        currentSSID != previousSSID
    ) {

        previousSSID =
            currentSSID;

        printConnectionInfo();
    }


    // =================================================
    // Send every 5 seconds
    // =================================================

    if (
        now - lastSend >= SEND_INTERVAL
    ) {

        lastSend = now;

        sendTestData();
    }


    delay(100);
}