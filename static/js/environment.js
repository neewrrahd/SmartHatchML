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

    const pollInterval = Math.max(
        1000,
        Number(panel.dataset.pollInterval) || 2000
    );

    const historyRefreshInterval = Math.max(
        10000,
        Number(panel.dataset.historyRefreshInterval) || 30000
    );

    let statusRequestInProgress = false;
    let historyRequestInProgress = false;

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
            heaterValue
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
            loadHistory()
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
            }, 0);
        });
    });

    refreshButton?.addEventListener("click", refreshAll);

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
});
