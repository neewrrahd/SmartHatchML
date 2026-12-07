/* SmartHatchML environment monitoring dashboard. */
document.addEventListener("DOMContentLoaded", () => {
    const panel = document.querySelector('[data-page-panel="environment"]');

    if (!panel) return;

    const $ = id => document.getElementById(id);

    const statusBadge = $("environment-page-status");
    const temperatureValue = $("environment-temperature");
    const humidityValue = $("environment-humidity");
    const temperatureTime = $("environment-temperature-time");
    const humidityTime = $("environment-humidity-time");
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

    let requestInProgress = false;
    let historyLoaded = false;
    let hasDisplayedReading = false;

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

    function clearCurrentValues(message) {
        if (temperatureValue) temperatureValue.textContent = "—";
        if (humidityValue) humidityValue.textContent = "—";

        if (temperatureTime) temperatureTime.textContent = message;
        if (humidityTime) humidityTime.textContent = message;
    }

    function updateCurrentValues(reading) {
        const recordedAt = formatTimestamp(
            reading.sampled_at || reading.recorded_at
        );
        const timestampLabel = reading.persisted
            ? "Recorded"
            : "Updated";

        if (temperatureValue) {
            temperatureValue.textContent =
                `${Number(reading.temperature_c).toFixed(2)} °C`;
        }

        if (humidityValue) {
            humidityValue.textContent =
                `${Number(reading.humidity_percent).toFixed(2)} %`;
        }

        if (temperatureTime) {
            temperatureTime.textContent = `${timestampLabel} ${recordedAt}`;
        }

        if (humidityTime) {
            humidityTime.textContent = `${timestampLabel} ${recordedAt}`;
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

        const validReadings = readings.filter(item =>
            Number.isFinite(Number(item[field]))
        );

        if (!validReadings.length) {
            const empty = document.createElement("p");
            empty.className = "environment-chart-empty";
            empty.textContent = "No recorded readings available yet.";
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
            "aria-label": "Historical environment readings chart"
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
        first.textContent = formatTimestamp(validReadings[0].recorded_at);

        const last = document.createElement("span");
        last.textContent = formatTimestamp(
            validReadings[validReadings.length - 1].recorded_at
        );

        axis.append(first, last);
        container.appendChild(axis);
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

            cell.colSpan = 3;
            cell.className = "environment-history-empty";
            cell.textContent = "No environment readings have been recorded.";

            row.appendChild(cell);
            historyBody.appendChild(row);
            return;
        }

        recent.forEach(reading => {
            const row = document.createElement("tr");

            const timeCell = document.createElement("td");
            timeCell.textContent = formatTimestamp(reading.recorded_at);

            const temperatureCell = document.createElement("td");
            temperatureCell.textContent =
                `${Number(reading.temperature_c).toFixed(2)} °C`;

            const humidityCell = document.createElement("td");
            humidityCell.textContent =
                `${Number(reading.humidity_percent).toFixed(2)} %`;

            row.append(timeCell, temperatureCell, humidityCell);
            historyBody.appendChild(row);
        });
    }

    async function loadHistory() {
        try {
            const response = await fetch("/api/environment/history?limit=100", {
                headers: { "Accept": "application/json" },
                cache: "no-store"
            });

            const data = await response.json();

            if (!response.ok || !data.success) {
                throw new Error(data.message || "Unable to load environment history.");
            }

            renderHistory(data.readings || []);
            historyLoaded = true;

        } catch (error) {
            console.error("Environment history error:", error);
            showFeedback(error.message, "error");
        }
    }

    async function sampleEnvironment(force = false) {
        if (requestInProgress || panel.hidden) return;

        requestInProgress = true;

        if (refreshButton && force) {
            refreshButton.disabled = true;
            refreshButton.textContent = "Reading Sensor...";
        }

        if (!hasDisplayedReading) {
            setStatus("Connecting...", "pending");
        }

        try {
            const response = await fetch("/api/environment/live", {
                method: "POST",
                headers: {
                    "Accept": "application/json",
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({ force }),
                cache: "no-store"
            });

            const data = await response.json();

            if (!response.ok || !data.success) {
                const error = new Error(
                    data.message || "Unable to read the environment sensor."
                );
                error.sensorStatus = data.sensor_status;
                error.lastReading = data.last_reading;
                throw error;
            }

            updateCurrentValues(data.reading);
            hasDisplayedReading = true;
            setStatus("Connected", "success");

            if (data.persisted) {
                showFeedback(
                    "A new sensor measurement was saved to history.",
                    "success"
                );
                await loadHistory();
            } else if (!historyLoaded) {
                showFeedback(
                    "Live monitoring is active. Historical readings are saved every 30 seconds.",
                    "success"
                );
                await loadHistory();
            } else if (force) {
                showFeedback("Live sensor reading refreshed.", "success");
            }

        } catch (error) {
            console.error("Environment sensor error:", error);

            if (error.lastReading && !hasDisplayedReading) {
                updateCurrentValues(error.lastReading);
                hasDisplayedReading = true;
            }

            if (error.sensorStatus === "error") {
                setStatus("Sensor Error", "error");
            } else {
                setStatus("Not Connected", "pending");
            }

            showFeedback(
                error.message || "The sensor is unavailable. Check the I2C connection.",
                "error"
            );

        } finally {
            requestInProgress = false;

            if (refreshButton && force) {
                refreshButton.disabled = false;
                refreshButton.textContent = "Refresh Readings";
            }
        }
    }

    document.querySelectorAll(
        '[data-page-link="environment"], [data-page-target="environment"]'
    ).forEach(button => {
        button.addEventListener("click", () => {
            window.setTimeout(() => {
                sampleEnvironment();
                loadHistory();
            }, 0);
        });
    });

    refreshButton?.addEventListener("click", () => sampleEnvironment(true));

    window.setInterval(() => {
        if (!panel.hidden) {
            sampleEnvironment();
        }
    }, pollInterval);

    window.setInterval(() => {
        if (!panel.hidden) {
            loadHistory();
        }
    }, historyRefreshInterval);
});
