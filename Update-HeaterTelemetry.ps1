[CmdletBinding()]
param(
    [switch]$CommitAndPush
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

function Write-Section {
    param([string]$Title)
    Write-Host ""
    Write-Host "========== $Title ==========" -ForegroundColor Cyan
}

function Get-Newline {
    param([string]$Content)
    if ($Content.Contains("`r`n")) { return "`r`n" }
    return "`n"
}

function Insert-AfterRegex {
    param(
        [string]$Content,
        [string]$Pattern,
        [string]$Insertion,
        [string]$Label
    )

    $matches = [regex]::Matches($Content, $Pattern)
    if ($matches.Count -ne 1) {
        throw "${Label}: expected exactly one insertion anchor; found $($matches.Count). No further changes made."
    }

    $match = $matches[0]
    return $Content.Substring(0, $match.Index + $match.Length) +
        $Insertion +
        $Content.Substring($match.Index + $match.Length)
}

function Save-ProjectFile {
    param(
        [string]$RelativePath,
        [string]$Content
    )

    $fullPath = Join-Path $script:RepoRoot $RelativePath
    $backupPath = "$fullPath.backup_heater_telemetry_$(Get-Date -Format 'yyyyMMdd_HHmmss_fff')"

    Copy-Item -LiteralPath $fullPath -Destination $backupPath
    [System.IO.File]::WriteAllText(
        $fullPath,
        $Content,
        [System.Text.UTF8Encoding]::new($false)
    )

    Write-Host "[UPDATED] $RelativePath" -ForegroundColor Green
    Write-Host "          Backup: $backupPath" -ForegroundColor DarkGray
}

function Read-ProjectFile {
    param([string]$RelativePath)

    $fullPath = Join-Path $script:RepoRoot $RelativePath
    if (!(Test-Path -LiteralPath $fullPath -PathType Leaf)) {
        throw "Required file not found: $RelativePath"
    }

    return [System.IO.File]::ReadAllText($fullPath)
}

function Write-NewProjectFile {
    param(
        [string]$RelativePath,
        [string]$Content
    )

    $fullPath = Join-Path $script:RepoRoot $RelativePath
    $directory = Split-Path -Parent $fullPath

    if (!(Test-Path -LiteralPath $directory)) {
        New-Item -ItemType Directory -Path $directory -Force | Out-Null
    }

    if (Test-Path -LiteralPath $fullPath) {
        $existing = [System.IO.File]::ReadAllText($fullPath)
        if ($existing -ne $Content) {
            $backupPath = "$fullPath.backup_heater_telemetry_$(Get-Date -Format 'yyyyMMdd_HHmmss_fff')"
            Copy-Item -LiteralPath $fullPath -Destination $backupPath
            [System.IO.File]::WriteAllText(
                $fullPath,
                $Content,
                [System.Text.UTF8Encoding]::new($false)
            )
            Write-Host "[UPDATED] $RelativePath" -ForegroundColor Green
            Write-Host "          Backup: $backupPath" -ForegroundColor DarkGray
        } else {
            Write-Host "[UNCHANGED] $RelativePath" -ForegroundColor Yellow
        }
    } else {
        [System.IO.File]::WriteAllText(
            $fullPath,
            $Content,
            [System.Text.UTF8Encoding]::new($false)
        )
        Write-Host "[CREATED] $RelativePath" -ForegroundColor Green
    }
}

# Resolve repository root from the current directory.
$RepoRootOutput = & git rev-parse --show-toplevel 2>$null
if ($LASTEXITCODE -ne 0 -or !$RepoRootOutput) {
    throw "Run this script from inside the SmartHatchML Git repository."
}
$script:RepoRoot = ($RepoRootOutput | Select-Object -First 1).Trim()
Set-Location $script:RepoRoot

Write-Section "REPOSITORY CHECK"
$branch = (& git branch --show-current).Trim()
Write-Host "Repository: $script:RepoRoot"
Write-Host "Branch:     $branch"

if ($branch -ne "feature/esp32-usb-controller") {
    throw "Expected branch feature/esp32-usb-controller, found '$branch'. Switch to the correct branch before continuing."
}

$requiredFiles = @(
    "database/models.py",
    "app/services/controller_service.py",
    "tests/test_controller_api.py",
    "firmware/esp32/src/main.cpp",
    "firmware/esp32/platformio.ini",
    "firmware/esp32/src/heater_controller.cpp",
    "firmware/esp32/src/heater_controller.h",
    "firmware/esp32/test/test_heater_controller/test_main.cpp"
)

foreach ($file in $requiredFiles) {
    if (!(Test-Path -LiteralPath (Join-Path $script:RepoRoot $file) -PathType Leaf)) {
        throw "Required project file is missing: $file. No files were modified."
    }
}

$stagedStatus = & git diff --cached --quiet
if ($LASTEXITCODE -ne 0) {
    throw "The Git index already contains staged changes. Commit or unstage those changes before running this automation."
}

# ---------------------------------------------------------------------------
# 1. DATABASE MODEL
# ---------------------------------------------------------------------------
Write-Section "UPDATING DATABASE MODEL"

$modelPath = "database/models.py"
$model = Read-ProjectFile $modelPath
$modelOriginal = $model
$nl = Get-Newline $model

if (!$model.Contains("heater_command = db.Column")) {
    $fieldPattern = '    heater_state = db\.Column\(\r?\n        db\.String\(10\),\r?\n        nullable=False,\r?\n        default="unknown"\r?\n    \)'
    $fieldAddition = $nl + $nl +
        '    heater_command = db.Column(' + $nl +
        '        db.String(10),' + $nl +
        '        nullable=True,' + $nl +
        '        default="unknown"' + $nl +
        '    )'

    $model = Insert-AfterRegex $model $fieldPattern $fieldAddition "ControllerTelemetry heater_state field"
} else {
    Write-Host "[SKIP] heater_command model field already exists." -ForegroundColor Yellow
}

if (!$model.Contains("check_controller_heater_command")) {
    $constraintPattern = '        CheckConstraint\(\r?\n            "heater_state IN \(''on'', ''off'', ''unknown''\)",\r?\n            name="check_controller_heater_state"\r?\n        \),'
    $constraintAddition = $nl + $nl +
        '        CheckConstraint(' + $nl +
        '            "heater_command IS NULL OR "' + $nl +
        '            "heater_command IN (''on'', ''off'', ''unknown'')",' + $nl +
        '            name="check_controller_heater_command"' + $nl +
        '        ),'

    $model = Insert-AfterRegex $model $constraintPattern $constraintAddition "ControllerTelemetry heater_state constraint"
} else {
    Write-Host "[SKIP] heater_command database constraint already exists." -ForegroundColor Yellow
}

if ($model -ne $modelOriginal) {
    Save-ProjectFile $modelPath $model
} else {
    Write-Host "[UNCHANGED] $modelPath" -ForegroundColor Yellow
}

# ---------------------------------------------------------------------------
# 2. CONTROLLER SERVICE
# ---------------------------------------------------------------------------
Write-Section "UPDATING CONTROLLER SERVICE"

$servicePath = "app/services/controller_service.py"
$service = Read-ProjectFile $servicePath
$serviceOriginal = $service
$nl = Get-Newline $service

if (!$service.Contains("VALID_HEATER_COMMANDS")) {
    $constantPattern = 'VALID_HEATER_STATES = \{\r?\n    "on",\r?\n    "off",\r?\n    "unknown",\r?\n\}'
    $constantAddition = $nl + $nl +
        'VALID_HEATER_COMMANDS = {' + $nl +
        '    "on",' + $nl +
        '    "off",' + $nl +
        '    "unknown",' + $nl +
        '}'

    $service = Insert-AfterRegex $service $constantPattern $constantAddition "VALID_HEATER_STATES"
} else {
    Write-Host "[SKIP] VALID_HEATER_COMMANDS already exists." -ForegroundColor Yellow
}

if (!$service.Contains('heater_command = payload.get("heater_command"')) {
    $sensorAnchor = '    sensor_status = payload.get("sensor_status")'
    $count = ([regex]::Matches($service, [regex]::Escape($sensorAnchor))).Count
    if ($count -ne 1) {
        throw "Expected exactly one sensor_status parsing anchor in controller_service.py; found $count."
    }

    $commandValidation = @'
    heater_command = payload.get("heater_command", "unknown")

    if not isinstance(heater_command, str):
        raise ValueError("heater_command must be a string.")

    heater_command = heater_command.strip().lower()

    if heater_command not in VALID_HEATER_COMMANDS:
        raise ValueError(
            "heater_command must be on, off, or unknown."
        )

'@
    $commandValidation = [regex]::Replace($commandValidation, '\r?\n', $nl)
    $index = $service.IndexOf($sensorAnchor, [System.StringComparison]::Ordinal)
    $service = $service.Substring(0, $index) +
        $commandValidation +
        $service.Substring($index)
} else {
    Write-Host "[SKIP] heater_command validation already exists." -ForegroundColor Yellow
}

if (!$service.Contains('"heater_command": heater_command,')) {
    $returnAnchor = '        "heater_state": heater_state,'
    $count = ([regex]::Matches($service, [regex]::Escape($returnAnchor))).Count
    if ($count -ne 1) {
        throw "Expected exactly one validated heater_state return field; found $count."
    }
    $service = $service.Replace(
        $returnAnchor,
        $returnAnchor + $nl + '        "heater_command": heater_command,'
    )
} else {
    Write-Host "[SKIP] heater_command validation output already exists." -ForegroundColor Yellow
}

if (!$service.Contains('"heater_command": telemetry.heater_command,')) {
    $serializerAnchor = '        "heater_state": telemetry.heater_state,'
    $count = ([regex]::Matches($service, [regex]::Escape($serializerAnchor))).Count
    if ($count -ne 1) {
        throw "Expected exactly one serialized heater_state field; found $count."
    }
    $service = $service.Replace(
        $serializerAnchor,
        $serializerAnchor + $nl + '        "heater_command": telemetry.heater_command,'
    )
} else {
    Write-Host "[SKIP] heater_command serializer field already exists." -ForegroundColor Yellow
}

if ($service -ne $serviceOriginal) {
    Save-ProjectFile $servicePath $service
} else {
    Write-Host "[UNCHANGED] $servicePath" -ForegroundColor Yellow
}

# ---------------------------------------------------------------------------
# 3. API TESTS
# ---------------------------------------------------------------------------
Write-Section "UPDATING CONTROLLER API TESTS"

$testsPath = "tests/test_controller_api.py"
$tests = Read-ProjectFile $testsPath
$testsOriginal = $tests
$nl = Get-Newline $tests

if (!$tests.Contains('"heater_command": "on"')) {
    $payloadAnchor = '        "heater_state": "on",'
    $count = ([regex]::Matches($tests, [regex]::Escape($payloadAnchor))).Count
    if ($count -ne 1) {
        throw "Expected exactly one valid_payload heater_state entry; found $count."
    }
    $tests = $tests.Replace(
        $payloadAnchor,
        $payloadAnchor + $nl + '        "heater_command": "on",'
    )
} else {
    Write-Host "[SKIP] valid_payload already includes heater_command." -ForegroundColor Yellow
}

$validAssertAnchor = '    assert data["telemetry"]["heater_state"] == "on"'
if (!$tests.Contains('assert data["telemetry"]["heater_command"] == "on"')) {
    $count = ([regex]::Matches($tests, [regex]::Escape($validAssertAnchor))).Count
    if ($count -lt 1) {
        throw "Could not find the valid telemetry heater_state assertion."
    }
    $tests = $tests.Replace(
        $validAssertAnchor,
        $validAssertAnchor + $nl +
        '    assert data["telemetry"]["heater_command"] == "on"'
    )
}

if (!$tests.Contains("def test_heater_command_is_saved")) {
    $testBlock = @'
@pytest.mark.parametrize(
    "command",
    ["on", "off", "unknown"]
)
def test_heater_command_is_saved(client, command):

    payload = valid_payload()
    payload["heater_command"] = command
    payload["heater_state"] = "unknown"

    response = client.post(
        "/api/controller/telemetry",
        json=payload,
        headers=auth_headers()
    )

    assert response.status_code == 201

    data = response.get_json()
    assert data["telemetry"]["heater_command"] == command
    assert data["telemetry"]["heater_state"] == "unknown"


def test_legacy_payload_without_heater_command_defaults_to_unknown(client):

    payload = valid_payload()
    payload.pop("heater_command")

    response = client.post(
        "/api/controller/telemetry",
        json=payload,
        headers=auth_headers()
    )

    assert response.status_code == 201
    assert response.get_json()["telemetry"]["heater_command"] == "unknown"


@pytest.mark.parametrize(
    "command",
    ["invalid", "", None, 1, True, []]
)
def test_invalid_heater_command_is_rejected(client, command):

    payload = valid_payload()
    payload["heater_command"] = command

    response = client.post(
        "/api/controller/telemetry",
        json=payload,
        headers=auth_headers()
    )

    assert response.status_code == 400
    assert response.get_json()["success"] is False


'@
    $testBlock = [regex]::Replace($testBlock, '\r?\n', $nl)
    $testAnchor = 'def test_sensor_error_accepts_unknown_heater_state(client):'
    $count = ([regex]::Matches($tests, [regex]::Escape($testAnchor))).Count
    if ($count -ne 1) {
        throw "Expected exactly one API test insertion anchor; found $count."
    }
    $index = $tests.IndexOf($testAnchor, [System.StringComparison]::Ordinal)
    $tests = $tests.Substring(0, $index) +
        $testBlock +
        $tests.Substring($index)
} else {
    Write-Host "[SKIP] heater_command API tests already exist." -ForegroundColor Yellow
}

$latestTestAnchor = 'def test_latest_returns_saved_telemetry(client):'
$latestStart = $tests.IndexOf($latestTestAnchor, [System.StringComparison]::Ordinal)
if ($latestStart -ge 0) {
    $latestEnd = $tests.IndexOf("def test_controller_history_returns_records_in_chronological_order", $latestStart)
    if ($latestEnd -lt 0) { $latestEnd = $tests.Length }
    $latestSection = $tests.Substring($latestStart, $latestEnd - $latestStart)

    if (!$latestSection.Contains('data["telemetry"]["heater_command"]')) {
        $latestSection = $latestSection.Replace(
            '    assert data["telemetry"]["heater_state"] == "on"',
            '    assert data["telemetry"]["heater_state"] == "on"' + $nl +
            '    assert data["telemetry"]["heater_command"] == "on"'
        )
        $tests = $tests.Substring(0, $latestStart) +
            $latestSection +
            $tests.Substring($latestEnd)
    }
}

if ($tests -ne $testsOriginal) {
    Save-ProjectFile $testsPath $tests
} else {
    Write-Host "[UNCHANGED] $testsPath" -ForegroundColor Yellow
}

# ---------------------------------------------------------------------------
# 4. ESP32 TELEMETRY JSON
# ---------------------------------------------------------------------------
Write-Section "UPDATING ESP32 TELEMETRY"

$firmwarePath = "firmware/esp32/src/main.cpp"
$firmware = Read-ProjectFile $firmwarePath
$firmwareOriginal = $firmware

if (!$firmware.Contains('"heater_command"')) {
    if (!$firmware.Contains("simulatedHeaterCommandOn")) {
        throw "simulatedHeaterCommandOn was not found in main.cpp. Refusing to guess the heater command variable."
    }

    $firmwareAnchor = 'payload += "\"heater_state\":\"";'
    $anchorCount = ([regex]::Matches($firmware, [regex]::Escape($firmwareAnchor))).Count

    if ($anchorCount -ne 1) {
        throw "Expected exactly one ESP32 heater_state JSON anchor; found $anchorCount. No firmware change made."
    }

    $nl = Get-Newline $firmware
    $anchorIndex = $firmware.IndexOf($firmwareAnchor, [System.StringComparison]::Ordinal)
    $lineStart = $firmware.LastIndexOf("`n", $anchorIndex)
    if ($lineStart -lt 0) {
        $lineStart = 0
    } else {
        $lineStart++
    }

    $indent = $firmware.Substring($lineStart, $anchorIndex - $lineStart)

    $firmwareAddition =
        $indent + 'payload += "\"heater_command\":\"";' + $nl +
        $indent + 'payload += simulatedHeaterCommandOn ? "on" : "off";' + $nl +
        $indent + 'payload += "\",";' + $nl

    $firmware = $firmware.Substring(0, $lineStart) +
        $firmwareAddition +
        $firmware.Substring($lineStart)
} else {
    Write-Host "[SKIP] ESP32 telemetry already contains heater_command." -ForegroundColor Yellow
}

if ($firmware -ne $firmwareOriginal) {
    Save-ProjectFile $firmwarePath $firmware
} else {
    Write-Host "[UNCHANGED] $firmwarePath" -ForegroundColor Yellow
}

# ---------------------------------------------------------------------------
# 5. SQLITE MIGRATION SCRIPT
# ---------------------------------------------------------------------------
Write-Section "CREATING SQLITE MIGRATION SCRIPT"

$migrationScript = @'
#!/usr/bin/env python3
"""Safely add heater_command to the SmartHatchML SQLite telemetry table."""

import argparse
import sqlite3
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE = PROJECT_ROOT / "instance" / "smarthatchml.db"

ALTER_SQL = """
ALTER TABLE controller_telemetry
ADD COLUMN heater_command VARCHAR(10) NULL
CHECK (
    heater_command IS NULL OR
    heater_command IN ('on', 'off', 'unknown')
)
"""


def create_backup(database_path: Path) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_path = database_path.with_name(
        f"{database_path.stem}.before_heater_command_{timestamp}{database_path.suffix}"
    )

    source = sqlite3.connect(str(database_path))
    destination = sqlite3.connect(str(backup_path))

    try:
        source.backup(destination)
    finally:
        destination.close()
        source.close()

    return backup_path


def get_columns(connection):
    rows = connection.execute(
        "PRAGMA table_info(controller_telemetry)"
    ).fetchall()
    return {row[1] for row in rows}


def main():
    parser = argparse.ArgumentParser(
        description="Add the nullable heater_command column to SmartHatchML SQLite."
    )
    parser.add_argument(
        "--db",
        default=str(DEFAULT_DATABASE),
        help="SQLite database path (defaults to instance/smarthatchml.db).",
    )
    args = parser.parse_args()

    database_path = Path(args.db).expanduser().resolve()

    if not database_path.is_file():
        raise SystemExit(f"Database file not found: {database_path}")

    with sqlite3.connect(str(database_path)) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }

        if "controller_telemetry" not in tables:
            raise SystemExit(
                "Table controller_telemetry was not found. No changes made."
            )

        columns = get_columns(connection)

    if "heater_command" in columns:
        with sqlite3.connect(str(database_path)) as connection:
            schema_row = connection.execute(
                "SELECT sql FROM sqlite_master "
                "WHERE type='table' AND name='controller_telemetry'"
            ).fetchone()

            schema_sql = schema_row[0] if schema_row else ""

            if "check" not in schema_sql.lower() or "heater_command" not in schema_sql:
                raise SystemExit(
                    "heater_command already exists, but its CHECK constraint "
                    "could not be verified. No changes made."
                )

            result = connection.execute("PRAGMA integrity_check").fetchone()[0]

        if result != "ok":
            raise SystemExit(f"SQLite integrity check failed: {result}")

        print("Migration already applied; no schema changes needed.")
        print(f"Database: {database_path}")
        print("SQLite integrity check: ok")
        return

    backup_path = create_backup(database_path)
    print(f"Database backup created: {backup_path}")

    connection = sqlite3.connect(str(database_path))

    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(ALTER_SQL)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    with sqlite3.connect(str(database_path)) as connection:
        columns = get_columns(connection)
        integrity = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        schema_row = connection.execute(
            "SELECT sql FROM sqlite_master "
            "WHERE type='table' AND name='controller_telemetry'"
        ).fetchone()

    if "heater_command" not in columns:
        raise SystemExit("Migration verification failed: heater_command is missing.")

    if not schema_row or "heater_command" not in schema_row[0]:
        raise SystemExit("Migration verification failed: column constraint is missing.")

    if integrity != "ok":
        raise SystemExit(f"SQLite integrity check failed: {integrity}")

    print("Migration completed successfully.")
    print(f"Database: {database_path}")
    print("Added: heater_command VARCHAR(10) NULL")
    print("Allowed values: on, off, unknown; NULL for historical records")
    print("SQLite integrity check: ok")


if __name__ == "__main__":
    main()
'@

Write-NewProjectFile "scripts/migrate_heater_command.py" $migrationScript

$piDeploymentScript = @'
#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(git rev-parse --show-toplevel)"
cd "$PROJECT_ROOT"

EXPECTED_BRANCH="feature/esp32-usb-controller"
CURRENT_BRANCH="$(git branch --show-current)"

if [[ "$CURRENT_BRANCH" != "$EXPECTED_BRANCH" ]]; then
    echo "ERROR: Expected branch $EXPECTED_BRANCH, found $CURRENT_BRANCH."
    exit 1
fi

if [[ -n "$(git status --porcelain)" ]]; then
    echo "ERROR: Working tree is not clean. Commit or preserve local changes before deployment."
    git status -sb
    exit 1
fi

echo
echo "========== SMART HATCH HEATER TELEMETRY DEPLOYMENT =========="
echo "Repository: $PROJECT_ROOT"
echo "Branch: $CURRENT_BRANCH"

echo
echo "========== UPDATE SOURCE =========="
git pull --ff-only

if [[ ! -x ".venv/bin/python" ]]; then
    echo "ERROR: .venv/bin/python was not found. Check the project virtual environment."
    exit 1
fi

source .venv/bin/activate

echo
echo "========== FULL BACKEND REGRESSION TESTS =========="
python -m pytest -q

echo
echo "========== SQLITE MIGRATION =========="
python scripts/migrate_heater_command.py

echo
echo "========== DATABASE SCHEMA VERIFICATION =========="
python - <<'PY'
from app import create_app
from database.database import db
from sqlalchemy import inspect

app = create_app()

with app.app_context():
    inspector = inspect(db.engine)
    columns = {
        column["name"]: column
        for column in inspector.get_columns("controller_telemetry")
    }

    if "heater_command" not in columns:
        raise SystemExit("FAIL: heater_command column is missing.")

    column = columns["heater_command"]
    print("Column:", column["name"])
    print("Type:", column["type"])
    print("Nullable:", column["nullable"])

    if not column["nullable"]:
        raise SystemExit("FAIL: heater_command should remain nullable for historical records.")

    print("PASS: database schema verified.")
PY

echo
echo "========== DEPLOYMENT PREPARATION COMPLETE =========="
echo "Backend tests passed and SQLite migration is verified."
echo "The Flask service has NOT been restarted by this script."
echo "Restart your existing SmartHatchML service using its normal project procedure when ready."
'@

Write-NewProjectFile "scripts/deploy_heater_telemetry_pi.sh" $piDeploymentScript

# ---------------------------------------------------------------------------
# 6. STATIC VALIDATION
# ---------------------------------------------------------------------------
Write-Section "STATIC VALIDATION"

$checks = @(
    @{ Path = "database/models.py"; Pattern = "heater_command = db.Column"; Name = "Database model field" },
    @{ Path = "database/models.py"; Pattern = "check_controller_heater_command"; Name = "Database CHECK constraint" },
    @{ Path = "app/services/controller_service.py"; Pattern = "VALID_HEATER_COMMANDS"; Name = "Service allowed values" },
    @{ Path = "app/services/controller_service.py"; Pattern = '"heater_command": heater_command'; Name = "Service validation output" },
    @{ Path = "app/services/controller_service.py"; Pattern = '"heater_command": telemetry.heater_command'; Name = "Service serializer" },
    @{ Path = "tests/test_controller_api.py"; Pattern = "test_legacy_payload_without_heater_command_defaults_to_unknown"; Name = "Legacy API compatibility test" },
    @{ Path = "tests/test_controller_api.py"; Pattern = "test_invalid_heater_command_is_rejected"; Name = "Invalid command API test" },
    @{ Path = "firmware/esp32/src/main.cpp"; Pattern = '"heater_command"'; Name = "ESP32 telemetry field" },
    @{ Path = "scripts/migrate_heater_command.py"; Pattern = "ALTER TABLE controller_telemetry"; Name = "SQLite migration script" },
    @{ Path = "scripts/deploy_heater_telemetry_pi.sh"; Pattern = "python -m pytest -q"; Name = "Raspberry Pi deployment script" }
)

foreach ($check in $checks) {
    $content = Read-ProjectFile $check.Path
    if ($content.Contains($check.Pattern)) {
        Write-Host "[PASS] $($check.Name)" -ForegroundColor Green
    } else {
        throw "[FAIL] $($check.Name) not found in $($check.Path)."
    }
}

Write-Section "GIT WHITESPACE CHECK"
& git diff --check
if ($LASTEXITCODE -ne 0) {
    throw "git diff --check failed. Fix whitespace issues before continuing."
}
Write-Host "[PASS] git diff --check" -ForegroundColor Green

# ---------------------------------------------------------------------------
# 7. RUN TESTS
# ---------------------------------------------------------------------------
Write-Section "PLATFORMIO BUILD"

$pioExe = Join-Path $env:USERPROFILE ".platformio\penv\Scripts\platformio.exe"
if (!(Test-Path -LiteralPath $pioExe)) {
    $pioCommand = Get-Command platformio -ErrorAction SilentlyContinue
    if (!$pioCommand) {
        $pioCommand = Get-Command pio -ErrorAction SilentlyContinue
    }
    if (!$pioCommand) {
        throw "PlatformIO executable was not found. Install/locate PlatformIO, then rerun this script."
    }
    $pioExe = $pioCommand.Source
}

& $pioExe run -d firmware/esp32 -e esp32dev
if ($LASTEXITCODE -ne 0) {
    throw "PlatformIO ESP32 build failed. No commit or push performed."
}
Write-Host "[PASS] ESP32 firmware build" -ForegroundColor Green

Write-Section "PLATFORMIO UNITY TESTS"
Write-Host "The Unity test environment uploads a temporary test image to the ESP32." -ForegroundColor Yellow
Write-Host "The script will restore the normal ESP32 application firmware immediately afterward." -ForegroundColor Yellow

$unityTestExitCode = 0
$restoreFirmwareExitCode = 0

try {
    & $pioExe test -d firmware/esp32 -e esp32test
    $unityTestExitCode = $LASTEXITCODE
}
finally {
    Write-Section "RESTORING NORMAL ESP32 APPLICATION FIRMWARE"
    & $pioExe run -d firmware/esp32 -e esp32dev -t upload
    $restoreFirmwareExitCode = $LASTEXITCODE
}

if ($restoreFirmwareExitCode -ne 0) {
    throw "Could not restore normal ESP32 application firmware after Unity tests. Upload it manually before disconnecting the board. No commit or push performed."
}
Write-Host "[PASS] Normal ESP32 application firmware restored." -ForegroundColor Green

if ($unityTestExitCode -ne 0) {
    throw "PlatformIO Unity tests failed. Normal application firmware was restored; no commit or push performed."
}
Write-Host "[PASS] ESP32 Unity tests" -ForegroundColor Green

Write-Section "OPTIONAL LOCAL BACKEND TESTS"

$pythonExe = Join-Path $script:RepoRoot ".venv\Scripts\python.exe"
if (Test-Path -LiteralPath $pythonExe) {
    & $pythonExe -m pytest -q
    if ($LASTEXITCODE -ne 0) {
        throw "Local backend tests failed. No commit or push performed."
    }
    Write-Host "[PASS] Full local Python test suite" -ForegroundColor Green
} else {
    Write-Warning "No Windows .venv found. The Raspberry Pi deployment script will run the full backend test suite before applying the SQLite migration."
}

# ---------------------------------------------------------------------------
# 8. COMMIT AND PUSH (OPT-IN)
# ---------------------------------------------------------------------------
if (!$CommitAndPush) {
    Write-Section "AUTOMATION COMPLETE - NOT COMMITTED"
    Write-Host "Source changes and migration script are ready." -ForegroundColor Green
    Write-Host "Firmware build and Unity tests passed."
    Write-Host "The Raspberry Pi deployment script will run the full backend test suite before migrating the production SQLite database."
    Write-Host ""
    Write-Host "Rerun with -CommitAndPush when you are ready to create and push the commit:" -ForegroundColor Yellow
    Write-Host ".\Update-HeaterTelemetry.ps1 -CommitAndPush" -ForegroundColor Yellow
    return
}

Write-Section "VERIFYING REMOTE BRANCH"
& git fetch origin
if ($LASTEXITCODE -ne 0) {
    throw "git fetch failed. No commit or push performed."
}

$upstreamOutput = & git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>$null
if ($LASTEXITCODE -eq 0 -and $upstreamOutput) {
    $upstream = ($upstreamOutput | Select-Object -First 1).Trim()
    $counts = (& git rev-list --left-right --count "$upstream...HEAD").Trim() -split '\s+'
    if ($counts.Count -ge 2 -and [int]$counts[0] -gt 0) {
        throw "Remote branch $upstream has commits not present locally. Pull/rebase before committing."
    }
}

Write-Section "STAGING SMART HATCH CHANGES"

$stagePaths = @(
    "database/models.py",
    "app/services/controller_service.py",
    "tests/test_controller_api.py",
    "scripts/migrate_heater_command.py",
    "scripts/deploy_heater_telemetry_pi.sh",
    "firmware/esp32/platformio.ini",
    "firmware/esp32/src/main.cpp",
    "firmware/esp32/src/heater_controller.cpp",
    "firmware/esp32/src/heater_controller.h",
    "firmware/esp32/test/test_heater_controller"
)

& git add -- $stagePaths
if ($LASTEXITCODE -ne 0) {
    throw "git add failed. No commit or push performed."
}

& git diff --cached --check
if ($LASTEXITCODE -ne 0) {
    throw "Staged diff has whitespace errors. No commit or push performed."
}

Write-Section "STAGED CHANGE SUMMARY"
& git diff --cached --stat

Write-Section "COMMIT"
& git commit -m "feat: separate heater command from physical state telemetry"
if ($LASTEXITCODE -ne 0) {
    throw "git commit failed. Review the Git status before retrying."
}

Write-Section "PUSH"
& git push -u origin HEAD
if ($LASTEXITCODE -ne 0) {
    throw "Commit was created locally, but push failed. Retry git push -u origin HEAD after resolving the network/remote issue."
}

Write-Section "SUCCESS"
Write-Host "Heater telemetry changes committed and pushed." -ForegroundColor Green
Write-Host "Branch: $branch"
& git status -sb
