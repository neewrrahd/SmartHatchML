/* SmartHatchML environment monitoring powered by ESP32 telemetry. */
document.addEventListener("DOMContentLoaded", () => {
    const panel = document.querySelector('[data-page-panel="environment"]');

    if (!panel) return;

    const $ = id => document.getElementById(id);

    const statusBadge = $("environment-page-status");
    const temperatureValue = $("environment-temperature");
    const humidityValue = $("environment-humidity");
    const temperatureTime = $("environment-temperature-time");
    const humidityTime = $("environment-humidity-time");
    const wifiValue = $("environment-wifi-rssi");
    const wifiTime = $("environment-wifi-time");
    const heaterValue = $("environment-heater-state");
    const heaterTime = $("environment-heater-time");
    const heaterCommandValue = $("environment-heater-command");
    const heaterCommandTime = $("environment-heater-command-time");
    const deviceValue = $("environment-device-id");
    const firmwareValue = $("environment-firmware-version");
    const lastSeenValue = $("environment-last-seen");
    const feedback = $("environment-feedback");
    const refreshButton = $("environment-refresh");
    const historyBody = $("environment-history-body");
    const historyCount = $("environment-history-count");
    const temperatureChart = $("environment-temperature-chart");
    const humidityChart = $("environment-humidity-chart");

    const controlStatus = $("environment-control-status");
    const controlAcknowledgement = $("environment-control-ack");
    const controlVersionLabel = $("environment-control-version");
    const automaticModeButton = $("environment-mode-automatic");
    const manualModeButton = $("environment-mode-manual");
    const manualControls = $("environment-manual-controls");
    const heaterOnButton = $("environment-heater-on");
    const heaterOffButton = $("environment-heater-off");
    const manualTargetInput = $("environment-manual-target");
    const targetSaveButton = $("environment-target-save");
    const activeTargetLabel = $("environment-active-target");
    let targetDirty = false;
    let lastControl = null;
    let controlGeneration = 0;

    const pollInterval = Math.max(
        1000,
        Number(panel.dataset.pollInterval) || 2000
    );

    // Keep command acknowledgement feedback responsive independently
    // from environmental telemetry polling.
    const controlPollInterval = Math.max(
        500,
        Number(panel.dataset.controlPollInterval) || 500
    );

    const historyRefreshInterval = Math.max(
        10000,
        Number(panel.dataset.historyRefreshInterval) || 30000
    );

    let statusRequestInProgress = false;
    let historyRequestInProgress = false;
    let controlStateRequestInProgress = false;
    let controlRequestInProgress = false;

    function setStatus(label, state = "pending") {
        if (!statusBadge) return;

        statusBadge.textContent = label;
        statusBadge.className = `status-badge status-${state}`;
    }

    function showFeedback(message, state = "info") {
        if (!feedback) return;

        feedback.textContent = message;
        feedback.dataset.state = state;
    }

    function formatTimestamp(value) {
        if (!value) return "—";

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) return "—";

        return date.toLocaleString([], {
            year: "numeric",
            month: "short",
            day: "2-digit",
            hour: "2-digit",
            minute: "2-digit",
            second: "2-digit"
        });
    }

    function formatNumber(value, decimals = 2) {
        const number = Number(value);
        return value !== null && value !== undefined && Number.isFinite(number)
            ? number.toFixed(decimals)
            : "—";
    }

    function formatHeaterState(value) {
        if (value === "on") return "ON";
        if (value === "off") return "OFF";
        return "Unknown";
    }

    function formatHeaterCommand(value) {
        if (value === "on") return "ON";
        if (value === "off") return "OFF";

        if (value === null || value === undefined) {
            return "Not Recorded";
        }

        return "Unknown";
    }

    function updateCurrentValues(telemetry, status) {
        const receivedAt = telemetry.received_at || status.last_seen_at;
        const timestampLabel = formatTimestamp(receivedAt);
        const age = Number(status.age_seconds);
        const ageLabel = Number.isFinite(age)
            ? ` · ${Math.floor(age)}s ago`
            : "";

        if (temperatureValue) {
            const value = formatNumber(telemetry.temperature_c);
            temperatureValue.textContent = value === "—" ? value : `${value} °C`;
        }

        if (humidityValue) {
            const value = formatNumber(telemetry.humidity_percent);
            humidityValue.textContent = value === "—" ? value : `${value} %`;
        }

        if (temperatureTime) {
            temperatureTime.textContent = `ESP32 reading · ${timestampLabel}${ageLabel}`;
        }

        if (humidityTime) {
            humidityTime.textContent = `ESP32 reading · ${timestampLabel}${ageLabel}`;
        }

        if (wifiValue) {
            const rssi = telemetry.wifi_rssi_dbm;
            wifiValue.textContent = (
                rssi !== null && rssi !== undefined && Number.isFinite(Number(rssi))
            ) ? `${Number(rssi)} dBm` : "—";
        }

        if (wifiTime) {
            wifiTime.textContent = "Reported by ESP32";
        }

        if (heaterValue) {
            heaterValue.textContent = formatHeaterState(telemetry.heater_state);
        }

        if (heaterTime) {
            heaterTime.textContent = telemetry.heater_state === "unknown"
                ? "Feedback not yet verified"
                : `Last reported ${timestampLabel}`;
        }

        if (heaterCommandValue) {
            heaterCommandValue.textContent =
                formatHeaterCommand(telemetry.heater_command);
        }

        if (heaterCommandTime) {
            const command = telemetry.heater_command;

            heaterCommandTime.textContent =
                command === "on" || command === "off"
                    ? `Controller request · ${timestampLabel}`
                    : command === null || command === undefined
                        ? "Not recorded in this reading"
                        : "Command status unavailable";
        }

        if (deviceValue) {
            deviceValue.textContent = telemetry.device_id || "—";
        }

        if (firmwareValue) {
            firmwareValue.textContent = telemetry.firmware_version || "—";
        }

        if (lastSeenValue) {
            lastSeenValue.textContent = timestampLabel;
            lastSeenValue.dateTime = receivedAt || "";
        }
    }

    function clearCurrentValues(message) {
        [
            temperatureValue,
            humidityValue,
            wifiValue,
            heaterValue,
            heaterCommandValue
        ].forEach(element => {
            if (element) element.textContent = "—";
        });

        if (temperatureTime) temperatureTime.textContent = message;
        if (humidityTime) humidityTime.textContent = message;
        if (wifiTime) wifiTime.textContent = message;
        if (heaterTime) heaterTime.textContent = message;
        if (heaterCommandTime) heaterCommandTime.textContent = message;
        if (deviceValue) deviceValue.textContent = "—";
        if (firmwareValue) firmwareValue.textContent = "—";
        if (lastSeenValue) {
            lastSeenValue.textContent = "—";
            lastSeenValue.removeAttribute("datetime");
        }
    }

    function updateControllerStatus(data) {
        const controllerStatus = data.controller_status || "not_connected";
        const sensorStatus = data.sensor_status || "not_connected";
        const telemetry = data.telemetry;

        if (telemetry) {
            updateCurrentValues(telemetry, data);
        } else {
            clearCurrentValues("No ESP32 telemetry received");
        }

        if (controllerStatus === "connected") {
            if (sensorStatus === "ok") {
                setStatus("Controller Connected", "success");
                showFeedback(
                    "Live environmental telemetry is being received from the ESP32.",
                    "success"
                );
            } else if (sensorStatus === "error") {
                setStatus("Sensor Error", "error");
                showFeedback(
                    "The ESP32 is online, but its SHT45 sensor reported an error.",
                    "error"
                );
            } else {
                setStatus("Sensor Not Connected", "pending");
                showFeedback(
                    "The ESP32 is online, but the SHT45 is not reporting valid readings.",
                    "error"
                );
            }

            return;
        }

        if (controllerStatus === "stale") {
            setStatus("Telemetry Stale", "pending");
            showFeedback(
                `No recent controller update. Last telemetry was received ${formatTimestamp(data.last_seen_at)}.`,
                "error"
            );
            return;
        }

        setStatus("Controller Not Connected", "pending");
        showFeedback(
            "No ESP32 telemetry has been received. Check the controller and local Wi-Fi connection.",
            "error"
        );
    }

    function setControlStatus(label, state = "pending") {
        if (!controlStatus) return;

        controlStatus.textContent = label;
        controlStatus.className = `status-badge status-${state}`;
    }

    function setControlButtonsDisabled(disabled) {
        [
            automaticModeButton,
            manualModeButton,
            heaterOnButton,
            heaterOffButton,
            manualTargetInput,
            targetSaveButton
        ].forEach(button => {
            if (button) button.disabled = disabled;
        });
    }

    function updateControlUI(data) {
        const control = data.control;

        if (!control) {
            setControlStatus("Control state unavailable", "error");
            if (controlAcknowledgement) {
                controlAcknowledgement.textContent = "Unable to read control state";
            }
            setControlButtonsDisabled(true);
            return;
        }

        const connected = data.controller_status === "connected";
        const sensorHealthy = data.sensor_status === "ok";
        const mode = control.mode || "automatic";
        const manualCommand = control.manual_command || "off";
        const busy = controlRequestInProgress;
        lastControl = control;
        if (activeTargetLabel) {
            const target = Number(control.target_temperature_c);
            activeTargetLabel.textContent = Number.isFinite(target)
                ? `Requested target: ${target.toFixed(1)} °C` : "Requested target: —";
        }
        if (manualTargetInput) {
            if (!targetDirty && document.activeElement !== manualTargetInput) {
                manualTargetInput.value = Number(control.manual_target_c ?? 37.5).toFixed(1);
            }
            manualTargetInput.disabled = !connected || mode !== "manual" || busy;
        }
        if (targetSaveButton) {
            targetSaveButton.disabled = !connected || mode !== "manual" || busy;
        }

        if (!connected) {
            setControlStatus("Controller Offline", "pending");
        } else if (control.acknowledged) {
            setControlStatus("Command Applied", "success");
        } else {
            setControlStatus("Awaiting ESP32", "pending");
        }

        if (controlAcknowledgement) {
            if (!connected) {
                controlAcknowledgement.textContent = "Controller offline";
            } else if (control.acknowledged) {
                controlAcknowledgement.textContent = "Applied by ESP32";
            } else {
                controlAcknowledgement.textContent = "Pending acknowledgement";
            }
        }

        if (controlVersionLabel) {
            controlVersionLabel.textContent =
                `Command version ${control.version} · ` +
                `Last acknowledged version ${control.acknowledged_version}`;
        }

        if (automaticModeButton) {
            automaticModeButton.setAttribute(
                "aria-pressed",
                mode === "automatic" ? "true" : "false"
            );
            automaticModeButton.disabled = !connected || busy;
        }

        if (manualModeButton) {
            manualModeButton.setAttribute(
                "aria-pressed",
                mode === "manual" ? "true" : "false"
            );
            manualModeButton.disabled = !connected || busy;
        }

        if (manualControls) {
            manualControls.hidden = mode !== "manual";
        }

        if (heaterOnButton) {
            heaterOnButton.setAttribute(
                "aria-pressed",
                mode === "manual" && manualCommand === "on" ? "true" : "false"
            );
            heaterOnButton.disabled =
                !connected || !sensorHealthy || mode !== "manual" || busy;
        }

        if (heaterOffButton) {
            heaterOffButton.setAttribute(
                "aria-pressed",
                mode === "manual" && manualCommand === "off" ? "true" : "false"
            );
            heaterOffButton.disabled =
                mode !== "manual" || busy;
        }
    }

    async function loadControlState() {
        if (controlStateRequestInProgress || controlRequestInProgress || panel.hidden) return;

        const generation = controlGeneration;
        controlStateRequestInProgress = true;

        try {
            const response = await fetch("/api/controller/control", {
                method: "GET",
                headers: { "Accept": "application/json" },
                cache: "no-store"
            });

            const data = await response.json();

            if (!response.ok || !data.success) {
                throw new Error(
                    data.message || "Unable to retrieve heater control state."
                );
            }

            if (generation === controlGeneration && !controlRequestInProgress) updateControlUI(data);

        } catch (error) {
            if (generation !== controlGeneration || controlRequestInProgress) return;
            console.error("Heater control state error:", error);
            setControlStatus("Control API Unavailable", "error");

            if (controlAcknowledgement) {
                controlAcknowledgement.textContent = "Unable to contact controller API";
            }

            setControlButtonsDisabled(true);

        } finally {
            controlStateRequestInProgress = false;
        }
    }

    async function sendControlRequest(mode, manualCommand = "off", target = undefined) {
        if (controlRequestInProgress) return;

        controlGeneration += 1;
        controlRequestInProgress = true;
        setControlButtonsDisabled(true);
        setControlStatus("Sending Request", "pending");

        try {
            const response = await fetch("/api/controller/control", {
                method: "POST",
                headers: {
                    "Accept": "application/json",
                    "Content-Type": "application/json"
                },
                credentials: "same-origin",
                body: JSON.stringify({
                    mode,
                    manual_command: manualCommand,
                    ...(target === undefined ? {} : {target_temperature_c: target})
                })
            });

            const data = await response.json();

            if (!response.ok || !data.success) {
                throw new Error(
                    data.message || "Unable to update heater control."
                );
            }

            targetDirty = false;
            lastControl = data.control;
            if (manualTargetInput) manualTargetInput.value = Number(data.control.manual_target_c).toFixed(1);
            showFeedback(
                data.message || "Control request saved. Waiting for ESP32.",
                "success"
            );

        } catch (error) {
            console.error("Heater control request error:", error);
            showFeedback(
                error.message || "Unable to send heater control request.",
                "error"
            );

        } finally {
            controlRequestInProgress = false;
            await loadControlState();
        }
    }

    function createSvgElement(name, attributes = {}) {
        const element = document.createElementNS(
            "http://www.w3.org/2000/svg",
            name
        );

        Object.entries(attributes).forEach(([key, value]) => {
            element.setAttribute(key, String(value));
        });

        return element;
    }

    function renderChart(container, readings, field, lineClass, pointClass) {
        if (!container) return;

        container.replaceChildren();

        const validReadings = readings.filter(item => {
            const value = item[field];

            return value !== null &&
                value !== undefined &&
                Number.isFinite(Number(value));
        });

        if (!validReadings.length) {
            const empty = document.createElement("p");
            empty.className = "environment-chart-empty";
            empty.textContent = "No controller readings available yet.";
            container.appendChild(empty);
            return;
        }

        const values = validReadings.map(item => Number(item[field]));
        const minimum = Math.min(...values);
        const maximum = Math.max(...values);
        const range = maximum - minimum || 1;
        const padding = range * 0.15;

        const low = minimum - padding;
        const high = maximum + padding;

        const width = 640;
        const height = 210;
        const left = 48;
        const right = 12;
        const top = 18;
        const bottom = 174;
        const plotWidth = width - left - right;
        const plotHeight = bottom - top;

        const svg = createSvgElement("svg", {
            viewBox: `0 0 ${width} ${height}`,
            role: "img",
            "aria-label": "Historical ESP32 controller readings chart"
        });

        for (let index = 0; index <= 4; index += 1) {
            const y = top + (plotHeight / 4) * index;
            const value = high - ((high - low) / 4) * index;

            svg.appendChild(createSvgElement("line", {
                x1: left,
                y1: y,
                x2: width - right,
                y2: y,
                class: "environment-chart-gridline"
            }));

            const label = createSvgElement("text", {
                x: left - 8,
                y: y + 4,
                "text-anchor": "end",
                class: "environment-chart-label"
            });

            label.textContent = value.toFixed(1);
            svg.appendChild(label);
        }

        const points = validReadings.map((reading, index) => {
            const x = validReadings.length === 1
                ? left + plotWidth / 2
                : left + (plotWidth * index / (validReadings.length - 1));

            const y = bottom -
                ((Number(reading[field]) - low) / (high - low)) * plotHeight;

            return { x, y, reading };
        });

        if (points.length > 1) {
            const polyline = createSvgElement("polyline", {
                points: points.map(point => `${point.x},${point.y}`).join(" "),
                class: `environment-chart-line ${lineClass}`
            });

            svg.appendChild(polyline);
        }

        points.forEach(point => {
            svg.appendChild(createSvgElement("circle", {
                cx: point.x,
                cy: point.y,
                r: 4,
                class: `environment-chart-point ${pointClass}`
            }));
        });

        container.appendChild(svg);

        const axis = document.createElement("div");
        axis.className = "environment-chart-axis";

        const first = document.createElement("span");
        first.textContent = formatTimestamp(validReadings[0].received_at);

        const last = document.createElement("span");
        last.textContent = formatTimestamp(
            validReadings[validReadings.length - 1].received_at
        );

        axis.append(first, last);
        container.appendChild(axis);
    }

    function appendCell(row, value) {
        const cell = document.createElement("td");
        cell.textContent = value;
        row.appendChild(cell);
    }

    function renderHistory(readings) {
        if (historyCount) {
            historyCount.textContent =
                `${readings.length} recorded reading${readings.length === 1 ? "" : "s"}`;
        }

        renderChart(
            temperatureChart,
            readings,
            "temperature_c",
            "environment-chart-line-temperature",
            "environment-chart-point-temperature"
        );

        renderChart(
            humidityChart,
            readings,
            "humidity_percent",
            "environment-chart-line-humidity",
            "environment-chart-point-humidity"
        );

        if (!historyBody) return;

        historyBody.replaceChildren();

        const recent = [...readings].reverse().slice(0, 20);

        if (!recent.length) {
            const row = document.createElement("tr");
            const cell = document.createElement("td");

            cell.colSpan = 7;
            cell.className = "environment-history-empty";
            cell.textContent = "No controller telemetry has been recorded.";

            row.appendChild(cell);
            historyBody.appendChild(row);
            return;
        }

        recent.forEach(reading => {
            const row = document.createElement("tr");

            appendCell(row, formatTimestamp(reading.received_at));

            const temperature = formatNumber(reading.temperature_c);
            appendCell(row, temperature === "—" ? temperature : `${temperature} °C`);

            const humidity = formatNumber(reading.humidity_percent);
            appendCell(row, humidity === "—" ? humidity : `${humidity} %`);

            appendCell(row, formatHeaterState(reading.heater_state));
            appendCell(row, formatHeaterCommand(reading.heater_command));

            const rssi = reading.wifi_rssi_dbm;
            appendCell(
                row,
                rssi === null || rssi === undefined ? "—" : `${Number(rssi)} dBm`
            );

            appendCell(
                row,
                String(reading.sensor_status || "unknown").replaceAll("_", " ").toUpperCase()
            );

            historyBody.appendChild(row);
        });
    }

    async function loadControllerStatus(force = false) {
        if (statusRequestInProgress || panel.hidden) return;

        statusRequestInProgress = true;

        if (refreshButton && force) {
            refreshButton.disabled = true;
            refreshButton.textContent = "Refreshing...";
        }

        try {
            const response = await fetch("/api/controller/status", {
                method: "GET",
                headers: { "Accept": "application/json" },
                cache: "no-store"
            });

            const data = await response.json();

            if (!response.ok || !data.success) {
                throw new Error(
                    data.message || "Unable to retrieve ESP32 controller status."
                );
            }

            updateControllerStatus(data);

            if (force) {
                showFeedback(
                    "Controller telemetry status refreshed.",
                    "success"
                );
            }

        } catch (error) {
            console.error("ESP32 controller status error:", error);
            setStatus("Backend Unavailable", "error");
            showFeedback(
                error.message || "Unable to contact the SmartHatchML controller API.",
                "error"
            );

        } finally {
            statusRequestInProgress = false;

            if (refreshButton && force) {
                refreshButton.disabled = false;
                refreshButton.textContent = "Refresh Telemetry";
            }
        }
    }

    async function loadHistory() {
        if (historyRequestInProgress || panel.hidden) return;

        historyRequestInProgress = true;

        try {
            const response = await fetch("/api/controller/history?limit=100", {
                method: "GET",
                headers: { "Accept": "application/json" },
                cache: "no-store"
            });

            const data = await response.json();

            if (!response.ok || !data.success) {
                throw new Error(
                    data.message || "Unable to load controller telemetry history."
                );
            }

            renderHistory(data.readings || []);

        } catch (error) {
            console.error("Controller telemetry history error:", error);
            showFeedback(error.message, "error");

        } finally {
            historyRequestInProgress = false;
        }
    }

    async function refreshAll() {
        if (refreshButton) {
            refreshButton.disabled = true;
            refreshButton.textContent = "Refreshing...";
        }

        await Promise.all([
            loadControllerStatus(true),
            loadHistory(),
            loadControlState()
        ]);

        if (refreshButton) {
            refreshButton.disabled = false;
            refreshButton.textContent = "Refresh Telemetry";
        }
    }

    document.querySelectorAll(
        '[data-page-link="environment"], [data-page-target="environment"]'
    ).forEach(button => {
        button.addEventListener("click", () => {
            window.setTimeout(() => {
                loadControllerStatus();
                loadHistory();
                loadControlState();
            }, 0);
        });
    });

    refreshButton?.addEventListener("click", refreshAll);

    if (!panel.hidden) {
        loadControlState();
    }

    automaticModeButton?.addEventListener("click", () => {
        sendControlRequest("automatic", "off");
    });

    manualModeButton?.addEventListener("click", () => {
        // Entering manual mode always starts with the software request OFF.
        sendControlRequest("manual", "off");
    });

    function readManualTarget() {
        if (!manualTargetInput || !manualTargetInput.value || !manualTargetInput.checkValidity()) {
            manualTargetInput?.reportValidity();
            return null;
        }
        return Number(manualTargetInput.value);
    }

    manualTargetInput?.addEventListener("input", () => { targetDirty = true; });
    targetSaveButton?.addEventListener("click", () => {
        const target = readManualTarget();
        if (target !== null && lastControl?.mode === "manual") {
            sendControlRequest("manual", lastControl.manual_command, target);
        }
    });
    heaterOnButton?.addEventListener("click", () => {
        const target = readManualTarget();
        if (target !== null) sendControlRequest("manual", "on", target);
    });

    heaterOffButton?.addEventListener("click", () => {
        sendControlRequest("manual", "off");
    });

    window.setInterval(() => {
        if (!panel.hidden) {
            loadControllerStatus();
        }
    }, pollInterval);

    window.setInterval(() => {
        if (!panel.hidden) {
            loadHistory();
        }
    }, historyRefreshInterval);

    window.setInterval(() => {
        if (!panel.hidden) {
            loadControlState();
        }
    }, controlPollInterval);
});
