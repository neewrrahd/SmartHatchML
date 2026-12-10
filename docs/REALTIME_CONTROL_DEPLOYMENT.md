# SmartHatchML Independent Heater Command Polling

## What changes

- ESP32 polls `GET /api/controller/command` independently of telemetry.
- ESP32 posts a matching acknowledgement to `POST /api/controller/command/ack`.
- Command polling target is 500 ms; actual latency depends on local Wi-Fi and HTTP response time.
- Environmental telemetry remains at 5 seconds; SHT45 sampling remains at 2 seconds.
- Dashboard control-state refresh is 500 ms; environmental status refresh remains at its configured interval.
- The existing version checks and 15-second manual lease remain in place.
- Physical relay output remains disabled. The firmware continues simulation only.

## Endpoint contract

### GET `/api/controller/command`

Requires `Authorization: Bearer <ESP32_API_TOKEN>`.

Returns `{ "success": true, "command": { mode, manual_command, version, acknowledged, acknowledged_device_id, ... } }`.

### POST `/api/controller/command/ack`

Requires the same bearer token and JSON fields:

- `device_id`
- `control_version`
- `control_mode`
- `manual_command`

The server acknowledges only if all values match the current desired control state. An outdated acknowledgement receives HTTP 409.

## Firmware URL derivation

The firmware derives `/api/controller/command` and `/api/controller/command/ack` from the configured telemetry URL by replacing the final `/telemetry` suffix. Keep `CONTROLLER_API_URL` ending in `/api/controller/telemetry`.

## Deployment safety

1. Back up the current working tree and database before applying.
2. Apply the included files without replacing `secrets.h` or `.env`.
3. Run Python tests and PlatformIO firmware build/unit tests.
4. Flash the ESP32 only after the build and unit tests pass.
5. Verify command polling and acknowledgements in simulation mode.
6. Do not enable a physical relay as part of this patch.
