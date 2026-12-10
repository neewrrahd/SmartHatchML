# Applying the SmartHatchML Heater Control Integration

This archive contains complete replacement files for the dashboard heater-control integration.
It does not contain `.env`, `secrets.h`, API tokens, camera captures, datasets, or the rest of the project.

## Before applying

1. Keep the current project folder as a backup, or make a copy of the three modified ESP32 files.
2. Confirm the active branch is `feature/esp32-usb-controller`.
3. Do not reset, stash, or discard existing work.
4. Extract this archive into the repository root and allow the included files to overwrite their matching paths.

The archive includes the latest heater controller header, implementation, and Unity tests from the source ZIP, extended with manual simulation mode and safety checks.

## Windows PowerShell

```powershell
$Repo = "C:\Users\dharr\Documents\SmartHatchML-ESP32-Development"

Expand-Archive `
  -LiteralPath "$env:USERPROFILE\Desktop\SmartHatchML_Heater_Control_Integration_Patch.zip" `
  -DestinationPath $Repo `
  -Force

Set-Location $Repo
git status -sb
```

If you save the ZIP somewhere other than the Desktop, update the archive path.

## Validation on Windows

Run the backend tests:

```powershell
Set-Location $Repo
.\.venv\Scripts\Activate.ps1
pytest -q
```

Build the ESP32 firmware:

```powershell
Set-Location "$Repo\firmware\esp32"

$pio = "$env:USERPROFILE\.platformio\penv\Scripts\platformio.exe"

& $pio run -e esp32dev
if ($LASTEXITCODE -ne 0) {
    throw "ESP32 firmware build failed."
}
```

Run the Unity tests on the connected ESP32:

```powershell
& $pio test -e esp32test
if ($LASTEXITCODE -ne 0) {
    throw "ESP32 heater controller tests failed."
}
```

The PlatformIO test environment uploads a test image to the ESP32. It is not the normal application firmware.

## Control behavior

- Automatic mode uses the current temporary 37.50 °C setpoint and 0.50 °C total hysteresis.
- Entering Manual mode always starts with the manual request OFF.
- Manual ON is rejected by Flask if the ESP32 is offline or the latest SHT45 status is not healthy.
- The ESP32 independently forces its simulated output OFF when the sensor is invalid, the configured maximum temperature cutoff is reached, or the 15-second manual command lease expires.
- The physical relay output remains disabled. No heater is energized.

The new `controller_control_state` SQLite table is created automatically by the existing `db.create_all()` startup call. No database rebuild or manual migration is required for this new table.

## Important

Do not commit or push until the backend regression tests and PlatformIO build/test both pass. Do not copy the integration to the Raspberry Pi until it has been validated locally. Keep the Flask application on the trusted local network; do not expose the unauthenticated dashboard to the public internet.
