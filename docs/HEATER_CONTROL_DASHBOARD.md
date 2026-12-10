# SmartHatchML Dashboard Heater Control

## Scope

This integration adds dashboard control for the ESP32 heater simulation.

- **Automatic:** the ESP32 uses the existing hysteresis controller.
- **Manual:** the ESP32 follows the dashboard's software ON/OFF request.
- Manual ON is rejected by the Raspberry Pi if the controller is offline or the SHT45 sensor is unhealthy.
- The ESP32 independently forces the simulated request OFF when the sensor is invalid, the temperature reaches the configured cutoff, or the manual command lease expires.
- Physical relay output remains disabled. No GPIO pin is configured or energized by this integration.

## Command transport

The dashboard writes the desired state to `controller_control_state`. Each change increments a monotonically increasing command version.

The ESP32 continues posting to `POST /api/controller/telemetry`. The telemetry request includes the last command version and operating state applied by the ESP32. The Flask response includes the latest desired command:

```json
{
  "command": {
    "mode": "manual",
    "manual_command": "on",
    "version": 2
  }
}
```

The ESP32 applies that command, then reports the applied version in its next telemetry request. Flask marks the command as acknowledged only when the reported version and values match the current desired state.

This reuses the existing authenticated telemetry connection; the API token remains on the ESP32 and is never sent to browser JavaScript.

## API

- `GET /api/controller/control` — dashboard control state and controller availability.
- `POST /api/controller/control` — update the desired mode and manual request.
- `POST /api/controller/telemetry` — authenticated telemetry upload; response also contains the current command.

Example dashboard request:

```json
{
  "mode": "manual",
  "manual_command": "off"
}
```

Use `mode: "automatic"` to return to automatic control. Automatic mode always clears the manual request to OFF.

Dashboard writes are same-origin checked. ESP32 telemetry requests continue to use the configured Bearer token.

## Database

`ControllerControlState` is a new table. The application calls `db.create_all()` during startup, so the table is created automatically on the next application start. Existing telemetry rows and the existing SQLite database are not rebuilt.

## Firmware dependencies

PlatformIO adds ArduinoJson 6.21.x to parse the command returned with telemetry.

## Manual command lease

A manual command is refreshed whenever a successful telemetry exchange returns the current command. If the ESP32 cannot refresh a manual command for 15 seconds, its simulated output is forced OFF until a fresh command is received.

## Verification sequence

1. Run the Flask backend regression tests.
2. Build the ESP32 firmware.
3. Run the heater controller Unity tests.
4. Start Flask and confirm ESP32 telemetry is accepted.
5. Open Environment Monitoring and verify the control state is acknowledged.
6. Switch to Manual and request OFF first.
7. Request ON only as a simulation test while monitoring sensor validity and temperature.
8. Switch back to Automatic and verify the command is acknowledged.

Do not connect or enable a physical relay using this development build. The provisional temperature setpoint and cutoff have not been validated for real incubation operation.
