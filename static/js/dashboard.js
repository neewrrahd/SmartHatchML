/* SmartHatchML dashboard: navigation, system status and incubation batches. */
document.addEventListener("DOMContentLoaded", () => {
    const $ = id => document.getElementById(id);
    const systemStatus = $("system-status");
    const sidebarSystemStatus = $("sidebar-system-status");
    const statusIndicators = document.querySelectorAll(".status-indicator");
    const batchForm = $("batch-form");
    const batchFormPanel = $("batch-form-panel");
    const batchList = $("batch-list");
    const batchDetail = $("batch-detail");
    const batchCount = $("batch-count");
    const batchFeedback = $("batch-feedback");
    const startMethod = $("start-method");
    const startDateField = $("start-date-field");
    const completedDaysField = $("completed-days-field");
    const startDateInput = $("start-date");
    const completedDaysInput = $("completed-days");
    const submitBatchButton = $("submit-batch");
    const sidebar = $("sidebar");
    const sidebarOverlay = $("sidebar-overlay");

    let batches = [];
    let selectedBatchId = null;
    let selectedBatch = null;
    let eggDetailsDialog = null;
    let previousEggTrigger = null;

    const pages = {
        overview: ["System Overview", "Overview"],
        batches: ["Incubation Batches", "Incubation Batches"],
        eggs: ["Egg Management", "Egg Management"],
        candling: ["Candling & ML", "Candling & ML"],
        environment: ["Environment Monitoring", "Environment Monitoring"],
        history: ["Activity History", "Activity History"],
        settings: ["System Settings", "Settings"]
    };

    const EGG_STATUSES = [
        { value: "incubating", label: "Incubating" },
        { value: "hatched", label: "Hatched" },
        { value: "removed", label: "Removed" },
        { value: "archived", label: "Archived" }
    ];

    // ---------------- Navigation ----------------

    function closeSidebar() {
        sidebar?.classList.remove("open");
        sidebarOverlay?.classList.remove("visible");
    }

    function setActivePage(name) {
        if (!pages[name]) return;

        document.querySelectorAll("[data-page-panel]").forEach(panel => {
            const active = panel.dataset.pagePanel === name;
            panel.hidden = !active;
            panel.classList.toggle("active", active);
        });

        document.querySelectorAll("[data-page-link]").forEach(link => {
            const active = link.dataset.pageLink === name;
            link.classList.toggle("active", active);

            if (active) link.setAttribute("aria-current", "page");
            else link.removeAttribute("aria-current");
        });

        $("page-title").textContent = pages[name][0];
        $("current-breadcrumb").textContent = pages[name][1];

        closeSidebar();
        window.scrollTo({ top: 0, behavior: "smooth" });
    }

    document.querySelectorAll("[data-page-link]").forEach(button => {
        button.addEventListener("click", () => setActivePage(button.dataset.pageLink));
    });

    document.querySelectorAll("[data-page-target]").forEach(button => {
        button.addEventListener("click", () => setActivePage(button.dataset.pageTarget));
    });

    $("sidebar-toggle")?.addEventListener("click", () => {
        const isOpen = sidebar?.classList.contains("open");

        sidebar?.classList.toggle("open", !isOpen);
        sidebarOverlay?.classList.toggle("visible", !isOpen);
    });

    sidebarOverlay?.addEventListener("click", closeSidebar);

    // ---------------- Utilities ----------------

    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, char => ({
            "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;"
        })[char]);
    }

    function localDateString() {
        const date = new Date();

        return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
    }

    function formatDate(value) {
        if (!value) return "Not available";

        const date = new Date(`${value}T00:00:00`);

        return Number.isNaN(date.getTime()) ? "Not available" : date.toLocaleDateString("en-PH", {
            year: "numeric",
            month: "short",
            day: "numeric"
        });
    }

    function number(value) {
        const result = Number(value);
        return Number.isFinite(result) ? result : 0;
    }

    function statusLabel(status) {
        return ({
            active: "Active",
            completed: "Completed",
            archived: "Archived",
            incubating: "Incubating",
            hatched: "Hatched",
            removed: "Removed"
        })[status] || "Unknown";
    }

    function statusClass(status) {
        return ["active", "completed", "archived", "incubating", "hatched", "removed"].includes(status)
            ? status : "unknown";
    }

    function setBadge(element, label, state = "pending") {
        if (!element) return;

        element.textContent = label;
        element.className = `status-badge status-${state}`;
    }

    function showFeedback(message, type = "success") {
        if (!batchFeedback) return;

        batchFeedback.textContent = message;
        batchFeedback.className = `form-feedback ${type}`;
        batchFeedback.hidden = false;
    }

    function clearFeedback() {
        if (!batchFeedback) return;

        batchFeedback.textContent = "";
        batchFeedback.className = "form-feedback";
        batchFeedback.hidden = true;
    }

    // ---------------- Backend and hardware status ----------------

    function updateBackendStatus(online) {
        if (systemStatus) {
            systemStatus.textContent = online ? "Backend Online" : "Backend Offline";
        }

        if (sidebarSystemStatus) {
            sidebarSystemStatus.textContent = online
                ? "Application is responding"
                : "Unable to reach the backend";
        }

        statusIndicators.forEach(dot => {
            dot.classList.toggle("online", online);
            dot.classList.toggle("offline", !online);
        });
    }

    function updateHardwareStatus(hardware) {
        if (!hardware) return;

        const camera = hardware.camera === "connected";
        const leds = hardware.candling_leds === "installed";

        setBadge(
            $("hardware-camera-status"),
            camera ? "Connected" : "Not Connected",
            camera ? "success" : "pending"
        );

        setBadge(
            $("hardware-led-status"),
            leds ? "Installed" : "Not Installed",
            leds ? "success" : "pending"
        );

        // The SHT45 is connected to the ESP32, not the Raspberry Pi I2C bus.
        // Its status is therefore updated by checkControllerHardwareStatus().
    }

    async function checkControllerHardwareStatus() {
        const controllerBadge = $("hardware-esp32-status");
        const sensorBadge = $("hardware-sht45-status");

        try {
            const response = await fetch("/api/controller/status", {
                method: "GET",
                headers: { "Accept": "application/json" },
                cache: "no-store"
            });

            if (!response.ok) {
                throw new Error(`Controller status request failed: ${response.status}`);
            }

            const data = await response.json();

            if (!data.success) {
                throw new Error(data.message || "Unable to read controller status.");
            }

            const controllerStatus = data.controller_status || "not_connected";
            const sensorStatus = data.sensor_status || "not_connected";

            const controllerLabels = {
                connected: ["Connected", "success"],
                stale: ["Stale", "pending"],
                not_connected: ["Not Connected", "pending"]
            };

            const controllerDisplay = controllerLabels[controllerStatus] ||
                ["Unknown", "pending"];

            setBadge(
                controllerBadge,
                controllerDisplay[0],
                controllerDisplay[1]
            );

            if (controllerStatus !== "connected") {
                setBadge(
                    sensorBadge,
                    controllerStatus === "stale" ? "Controller Stale" : "Waiting for ESP32",
                    "pending"
                );
            } else if (sensorStatus === "ok") {
                setBadge(sensorBadge, "Connected", "success");
            } else if (sensorStatus === "error") {
                setBadge(sensorBadge, "Sensor Error", "removed");
            } else {
                setBadge(sensorBadge, "Not Connected", "pending");
            }

        } catch (error) {
            setBadge(controllerBadge, "Unavailable", "removed");
            setBadge(sensorBadge, "Unknown", "pending");
            console.error("ESP32 controller status error:", error);
        }
    }

    async function checkSystemHealth() {
        try {
            const response = await fetch("/api/health", {
                method: "GET",
                headers: {
                    "Accept": "application/json"
                },
                cache: "no-store"
            });

            if (!response.ok) {
                throw new Error(`Health check failed: ${response.status}`);
            }

            const data = await response.json();

            updateBackendStatus(data.status === "ok");
            updateHardwareStatus(data.hardware);

            console.log("SmartHatchML Health:", data);

        } catch (error) {
            updateBackendStatus(false);
            console.error("SmartHatchML connection error:", error);
        }
    }

    // ---------------- Overview ----------------

    function renderRecentBatches() {
        const container = $("overview-recent-batches");

        if (!container) return;

        if (!batches.length) {
            container.innerHTML = `
                <div class="empty-state compact-empty">
                    <div class="empty-state-icon">+</div>
                    <h4>No batches registered</h4>
                    <p>Create an incubation batch to begin tracking your chicken eggs.</p>
                    <button type="button"
                            class="button button-primary button-small"
                            data-open-batches-page>
                        Open Incubation Batches
                    </button>
                </div>`;

            container.querySelector("[data-open-batches-page]")
                ?.addEventListener("click", () => setActivePage("batches"));

            return;
        }

        container.innerHTML = batches.slice(0, 5).map(batch => `
            <button type="button"
                    class="recent-batch-row"
                    data-open-batch="${number(batch.id)}">

                <span class="recent-batch-main">
                    <strong>${escapeHTML(batch.batch_code)}</strong>
                    <small>Started ${formatDate(batch.start_date)}</small>
                </span>

                <span class="recent-batch-meta">
                    <strong>Day ${number(batch.incubation_day)}</strong>
                    <small>${number(batch.egg_count)} eggs</small>
                </span>

                <span class="status-badge status-${statusClass(batch.status)}">
                    ${statusLabel(batch.status)}
                </span>

            </button>`).join("");

        container.querySelectorAll("[data-open-batch]").forEach(button => {
            button.addEventListener("click", async () => {
                const id = Number(button.dataset.openBatch);

                setActivePage("batches");

                if (!Number.isInteger(id)) return;

                selectedBatchId = id;

                renderBatchList();

                await loadBatchDetails(id);
            });
        });
    }

    function updateOverview() {
        const active = batches.filter(batch => batch.status === "active").length;

        const eggs = batches.reduce(
            (sum, batch) => sum + number(batch.egg_count),
            0
        );

        if ($("overview-batch-count")) {
            $("overview-batch-count").textContent = batches.length;
        }

        if ($("overview-active-count")) {
            $("overview-active-count").textContent = active;
        }

        if ($("overview-egg-count")) {
            $("overview-egg-count").textContent = eggs;
        }

        const selected = batches.find(
            batch => String(batch.id) === String(selectedBatchId)
        );

        const content = $("overview-current-batch-content");
        const empty = $("overview-current-batch-empty");

        if (selected) {
            $("overview-current-batch-code").textContent =
                selected.batch_code || "Unnamed batch";

            $("overview-current-batch-day").textContent =
                `Day ${number(selected.incubation_day)}`;

            $("overview-current-batch-eggs").textContent =
                `${number(selected.egg_count)} eggs registered`;

            setBadge(
                $("overview-current-batch-status"),
                statusLabel(selected.status),
                statusClass(selected.status)
            );

            if (content) content.hidden = false;
            if (empty) empty.hidden = true;

        } else {
            if (content) content.hidden = true;
            if (empty) empty.hidden = false;
        }

        renderRecentBatches();
    }

    // ---------------- Batch form ----------------

    function updateStartingMethod() {
        if (!startMethod || !startDateField || !completedDaysField) return;

        const useCompletedDays = startMethod.value === "completed_days";

        startDateField.hidden = useCompletedDays;
        completedDaysField.hidden = !useCompletedDays;

        if (startDateInput) {
            startDateInput.required = !useCompletedDays;
        }

        if (completedDaysInput) {
            completedDaysInput.required = useCompletedDays;
        }
    }

    function initializeStartDate() {
        if (!startDateInput) return;

        startDateInput.max = localDateString();
        startDateInput.value = localDateString();
    }

    function openBatchForm() {
        setActivePage("batches");

        if (batchFormPanel) {
            batchFormPanel.hidden = false;
            clearFeedback();

            batchFormPanel.scrollIntoView({
                behavior: "smooth",
                block: "nearest"
            });
        }

        $("batch-code")?.focus();
    }

    $("overview-create-batch")?.addEventListener("click", openBatchForm);
    $("toggle-batch-form")?.addEventListener("click", openBatchForm);

    $("cancel-batch")?.addEventListener("click", () => {
        batchForm?.reset();

        initializeStartDate();
        updateStartingMethod();

        if (batchFormPanel) {
            batchFormPanel.hidden = true;
        }

        clearFeedback();
    });

    startMethod?.addEventListener("change", updateStartingMethod);

    // ---------------- Batch and egg rendering ----------------

    function renderBatchList() {
        if (!batchList || !batchCount) return;

        if (!batches.length) {
            batchCount.textContent = "0 registered batches";

            batchList.innerHTML = `
                <div class="empty-state compact-empty">
                    <div class="empty-state-icon">+</div>
                    <h4>No Incubation Batches</h4>
                    <p>Create your first incubation batch to start managing your chicken eggs.</p>
                </div>`;

            return;
        }

        batchCount.textContent =
            `${batches.length} registered batch${batches.length === 1 ? "" : "es"}`;

        batchList.innerHTML = batches.map(batch => {
            const selected =
                String(batch.id) === String(selectedBatchId);

            return `
                <button type="button"
                        class="batch-card ${selected ? "selected" : ""}"
                        data-batch-id="${number(batch.id)}"
                        aria-pressed="${selected}">

                    <span class="batch-card-top">
                        <strong>${escapeHTML(batch.batch_code)}</strong>
                        <span class="status-badge status-${statusClass(batch.status)}">
                            ${statusLabel(batch.status)}
                        </span>
                    </span>

                    <span class="batch-card-information">
                        <span>
                            <strong>Day ${number(batch.incubation_day)}</strong>
                            of incubation
                        </span>
                        <span>${number(batch.egg_count)} eggs</span>
                    </span>

                    <span class="batch-card-date">
                        Started ${formatDate(batch.start_date)}
                    </span>

                </button>`;
        }).join("");
    }

    function renderEmptyBatchDetails() {
        selectedBatch = null;

        if (!batchDetail) return;

        batchDetail.innerHTML = `
            <div class="empty-state">
                <div class="empty-state-icon">30</div>
                <h4>Select an Incubation Batch</h4>
                <p>Choose a registered batch to view its incubation day and individual egg records.</p>
            </div>`;
    }

    // ---------------- Clickable egg positions ----------------

    function eggSlotMarkup(egg, batch = selectedBatch) {
        const position = number(egg.position);
        const eggId = number(egg.id);
        const eggCode = egg.egg_code || `Egg ${position}`;
        const currentBatchId = batch ? number(batch.id) : number(selectedBatchId);

        return `
            <button
                type="button"
                class="egg-slot egg-slot-button egg-${statusClass(egg.status)}"
                data-egg-id="${eggId}"
                data-egg-position="${position}"
                data-batch-id="${currentBatchId}"
                title="View ${escapeHTML(eggCode)} details"
                aria-label="View details for ${escapeHTML(eggCode)}, position ${position}, status ${statusLabel(egg.status)}">

                <span class="egg-position">
                    ${String(position).padStart(2, "0")}
                </span>

                <span class="egg-status-text">
                    ${statusLabel(egg.status)}
                </span>

            </button>`;
    }

    // ---------------- Individual egg details ----------------

    function addEggDetailsStyles() {
        if ($("egg-details-modal-styles")) return;

        const style = document.createElement("style");
        style.id = "egg-details-modal-styles";
        style.textContent = `
            .egg-slot-button {
                appearance: none;
                -webkit-appearance: none;
                width: 100%;
                color: inherit;
                font: inherit;
                text-align: center;
                cursor: pointer;
                transition: transform 160ms ease, box-shadow 160ms ease, filter 160ms ease;
            }

            .egg-slot-button:hover {
                filter: brightness(0.98);
                transform: translateY(-2px);
                box-shadow: 0 5px 12px rgba(23, 59, 92, 0.10);
            }

            .egg-slot-button:active {
                transform: translateY(0);
            }

            .egg-slot-button:focus-visible {
                outline: 3px solid var(--primary, #173b5c);
                outline-offset: 3px;
                position: relative;
                z-index: 1;
            }

            .egg-details-dialog {
                position: fixed;
                inset: 0;
                margin: auto;

                width: min(440px, calc(100vw - 32px));
                max-width: 440px;

                height: fit-content;
                max-height: min(85vh, 720px);

                padding: 0;
                border: 1px solid var(--border, #e2e8ee);
                border-radius: 18px;

                color: var(--text, #243247);
                background: var(--surface, #ffffff);

                box-shadow: 0 24px 70px rgba(15, 35, 55, 0.24);

                overflow: auto;
            }


            .egg-details-dialog::backdrop {
                background: rgba(12, 29, 45, 0.58);
                backdrop-filter: blur(3px);
            }

            .egg-details-dialog[open] {
                animation: egg-dialog-appear 160ms ease-out;
            }

            @keyframes egg-dialog-appear {
                from { opacity: 0; transform: translateY(8px) scale(0.985); }
                to { opacity: 1; transform: translateY(0) scale(1); }
            }

            .egg-details-modal-header {
                display: flex;
                align-items: flex-start;
                justify-content: space-between;
                gap: 16px;
                padding: 22px 24px 18px;
                border-bottom: 1px solid var(--border, #e2e8ee);
            }

            .egg-details-modal-header h3 {
                margin: 4px 0 0;
                font-size: 1.25rem;
                line-height: 1.35;
            }

            .egg-details-modal-eyebrow {
                margin: 0;
                color: var(--muted, #8290a2);
                font-size: 0.68rem;
                font-weight: 700;
                letter-spacing: 0.12em;
                text-transform: uppercase;
            }

            .egg-details-close {
                display: inline-grid;
                place-items: center;
                flex: 0 0 36px;
                width: 36px;
                height: 36px;
                padding: 0;
                border: 1px solid var(--border, #e2e8ee);
                border-radius: 10px;
                color: var(--text, #243247);
                background: var(--background, #f4f6f9);
                font-size: 1.25rem;
                line-height: 1;
                cursor: pointer;
            }

            .egg-details-close:hover {
                background: #eaf1f7;
            }

            .egg-details-modal-body {
                padding: 22px 24px 24px;
            }

            .egg-details-status-row {
                display: flex;
                align-items: center;
                justify-content: space-between;
                gap: 12px;
                margin-bottom: 18px;
                padding: 14px 16px;
                border: 1px solid var(--border, #e2e8ee);
                border-radius: 12px;
                background: var(--background, #f7f9fb);
            }

            .egg-details-status-row > span:first-child {
                color: var(--muted, #8290a2);
                font-size: 0.82rem;
            }

            .egg-details-grid {
                display: grid;
                grid-template-columns: repeat(2, minmax(0, 1fr));
                gap: 10px;
            }

            .egg-details-field {
                min-width: 0;
                padding: 13px 14px;
                border: 1px solid var(--border, #e2e8ee);
                border-radius: 11px;
                background: var(--surface, #ffffff);
            }

            .egg-details-field span {
                display: block;
                margin-bottom: 6px;
                color: var(--muted, #8290a2);
                font-size: 0.72rem;
            }

            .egg-details-field strong {
                display: block;
                overflow-wrap: anywhere;
                color: var(--text, #243247);
                font-size: 0.91rem;
            }

            .egg-details-note {
                margin: 16px 0 0;
                padding: 12px 14px;
                border-radius: 10px;
                color: var(--muted, #66768a);
                background: var(--background, #f4f6f9);
                font-size: 0.78rem;
                line-height: 1.5;
            }

            .egg-status-editor {
                margin-top: 18px;
                padding: 16px;
                border: 1px solid var(--border, #e2e8ee);
                border-radius: 12px;
                background: var(--background, #f7f9fb);
            }

            .egg-status-editor label {
                display: block;
                margin-bottom: 8px;
                color: var(--text, #243247);
                font-size: 0.82rem;
                font-weight: 700;
            }

            .egg-status-select {
                display: block;
                width: 100%;
                min-height: 42px;
                padding: 9px 12px;
                border: 1px solid var(--border, #d9e0e8);
                border-radius: 9px;
                color: var(--text, #243247);
                background: var(--surface, #ffffff);
                font: inherit;
                font-size: 0.88rem;
            }

            .egg-status-select:focus {
                outline: 3px solid rgba(23, 59, 92, 0.14);
                border-color: var(--primary, #173b5c);
            }

            .egg-status-actions {
                display: flex;
                justify-content: flex-end;
                margin-top: 12px;
            }

            .egg-status-actions button {
                min-width: 150px;
            }

            .egg-status-feedback {
                min-height: 1.1em;
                margin: 10px 0 0;
                color: var(--muted, #8290a2);
                font-size: 0.78rem;
                line-height: 1.45;
            }

            .egg-status-feedback.success {
                color: #24865d;
            }

            .egg-status-feedback.error {
                color: #c34e4e;
            }

            .egg-details-modal-footer {
                display: flex;
                justify-content: flex-end;
                padding: 0 24px 22px;
            }

            .egg-details-modal-footer button {
                min-width: 100px;
            }

            @media (max-width: 480px) {
                .egg-details-modal-header,
                .egg-details-modal-body {
                    padding-left: 18px;
                    padding-right: 18px;
                }

                .egg-details-grid {
                    grid-template-columns: 1fr;
                }

                .egg-details-modal-footer {
                    padding-left: 18px;
                    padding-right: 18px;
                }
            }
        `;
        document.head.appendChild(style);
    }

    function ensureEggDetailsDialog() {
        if (eggDetailsDialog) return eggDetailsDialog;

        addEggDetailsStyles();

        eggDetailsDialog = document.createElement("dialog");
        eggDetailsDialog.id = "egg-details-dialog";
        eggDetailsDialog.className = "egg-details-dialog";
        eggDetailsDialog.setAttribute("aria-labelledby", "egg-details-title");

        eggDetailsDialog.innerHTML = `
            <div class="egg-details-modal-header">
                <div>
                    <p class="egg-details-modal-eyebrow">Individual egg record</p>
                    <h3 id="egg-details-title">Egg Details</h3>
                </div>
                <button
                    type="button"
                    class="egg-details-close"
                    data-close-egg-dialog
                    aria-label="Close egg details">
                    &times;
                </button>
            </div>

            <div class="egg-details-modal-body" id="egg-details-modal-body"></div>

            <div class="egg-details-modal-footer">
                <button
                    type="button"
                    class="button button-secondary"
                    data-close-egg-dialog>
                    Close
                </button>
            </div>
        `;

        document.body.appendChild(eggDetailsDialog);

        eggDetailsDialog.querySelectorAll("[data-close-egg-dialog]").forEach(button => {
            button.addEventListener("click", closeEggDetailsDialog);
        });

        eggDetailsDialog.addEventListener("click", event => {
            if (event.target === eggDetailsDialog) {
                closeEggDetailsDialog();
            }
        });

        eggDetailsDialog.addEventListener("close", () => {
            if (previousEggTrigger && typeof previousEggTrigger.focus === "function") {
                previousEggTrigger.focus();
            }

            previousEggTrigger = null;
        });

        return eggDetailsDialog;
    }

    function closeEggDetailsDialog() {
        if (!eggDetailsDialog) return;

        if (typeof eggDetailsDialog.close === "function" && eggDetailsDialog.open) {
            eggDetailsDialog.close();
        } else {
            eggDetailsDialog.removeAttribute("open");
        }
    }

    function showEggDetails(
        egg,
        batch,
        trigger = null,
        feedbackMessage = "",
        feedbackType = ""
    ) {
        if (!egg || !batch) return;

        const dialog = ensureEggDetailsDialog();
        const body = $("egg-details-modal-body");

        if (!body) return;

        const position = number(egg.position);
        const eggCode = egg.egg_code || `Egg ${String(position).padStart(2, "0")}`;
        const currentStatus = EGG_STATUSES.some(
            item => item.value === egg.status
        )
            ? egg.status
            : "incubating";

        const status = statusClass(currentStatus);

        const statusOptions = EGG_STATUSES.map(item => `
            <option
                value="${item.value}"
                ${item.value === currentStatus ? "selected" : ""}>
                ${item.label}
            </option>
        `).join("");

        const feedbackClass = ["success", "error"].includes(feedbackType)
            ? feedbackType
            : "";

        $("egg-details-title").textContent =
            `Egg ${String(position).padStart(2, "0")}`;

        body.innerHTML = `
            <div class="egg-details-status-row">
                <span>Current egg status</span>
                <span class="status-badge status-${status}">
                    ${statusLabel(currentStatus)}
                </span>
            </div>

            <div class="egg-details-grid">
                <div class="egg-details-field">
                    <span>Egg Code</span>
                    <strong>${escapeHTML(eggCode)}</strong>
                </div>

                <div class="egg-details-field">
                    <span>Tray Position</span>
                    <strong>${String(position).padStart(2, "0")} of 30</strong>
                </div>

                <div class="egg-details-field">
                    <span>Incubation Batch</span>
                    <strong>${escapeHTML(batch.batch_code || "Unnamed batch")}</strong>
                </div>

                <div class="egg-details-field">
                    <span>Incubation Day</span>
                    <strong>Day ${number(batch.incubation_day)}</strong>
                </div>

                <div class="egg-details-field">
                    <span>Incubation Start Date</span>
                    <strong>${formatDate(batch.start_date)}</strong>
                </div>

                <div class="egg-details-field">
                    <span>Egg Record ID</span>
                    <strong>${number(egg.id) || "Not available"}</strong>
                </div>
            </div>

            <div class="egg-status-editor">
                <label for="egg-status-select">Update Egg Status</label>

                <select
                    id="egg-status-select"
                    class="egg-status-select"
                    aria-label="Select egg status">
                    ${statusOptions}
                </select>

                <div class="egg-status-actions">
                    <button
                        type="button"
                        class="button button-primary"
                        id="save-egg-status">
                        Save Status Changes
                    </button>
                </div>

                <p
                    id="egg-status-feedback"
                    class="egg-status-feedback ${feedbackClass}"
                    role="status"
                    aria-live="polite">${escapeHTML(feedbackMessage)}</p>
            </div>

            <p class="egg-details-note">
                Update the saved status when an egg is confirmed as hatched,
                removed, or archived. Candling results will be managed separately.
            </p>
        `;

        previousEggTrigger = trigger || document.activeElement;

        if (typeof dialog.showModal === "function") {
            if (!dialog.open) dialog.showModal();
        } else {
            dialog.setAttribute("open", "");
        }

        $("save-egg-status")?.addEventListener("click", () => {
            updateEggStatus(egg, batch, trigger);
        });

        dialog.querySelector("[data-close-egg-dialog]")?.focus();
    }

    async function updateEggStatus(egg, batch, trigger = null) {
        const statusSelect = $("egg-status-select");
        const saveButton = $("save-egg-status");
        const feedback = $("egg-status-feedback");

        if (!egg || !batch || !statusSelect || !saveButton || !feedback) {
            return;
        }

        const newStatus = statusSelect.value;
        const currentStatus = egg.status;
        const triggerContainerId = trigger?.closest("#egg-management-grid")
            ? "egg-management-grid"
            : "batch-detail";

        if (!EGG_STATUSES.some(item => item.value === newStatus)) {
            feedback.textContent = "Please select a valid egg status.";
            feedback.className = "egg-status-feedback error";
            return;
        }

        if (newStatus === currentStatus) {
            feedback.textContent = "No status changes to save.";
            feedback.className = "egg-status-feedback";
            return;
        }

        const eggCode = egg.egg_code ||
            `Egg ${String(number(egg.position)).padStart(2, "0")}`;

        const confirmed = window.confirm(
            `Change ${eggCode} from ${statusLabel(currentStatus)} to ${statusLabel(newStatus)}?`
        );

        if (!confirmed) {
            statusSelect.value = currentStatus;
            return;
        }

        statusSelect.disabled = true;
        saveButton.disabled = true;
        saveButton.textContent = "Saving...";
        feedback.textContent = "Saving egg status...";
        feedback.className = "egg-status-feedback";

        try {
            const response = await fetch(
                `/api/eggs/${encodeURIComponent(number(egg.id))}/status`,
                {
                    method: "PATCH",
                    headers: {
                        "Content-Type": "application/json",
                        "Accept": "application/json"
                    },
                    body: JSON.stringify({
                        status: newStatus
                    })
                }
            );

            const data = await response.json().catch(() => ({}));

            if (!response.ok || !data.success) {
                throw new Error(
                    data.error || "Unable to update egg status."
                );
            }

            // Reload the selected batch so the tray and status totals
            // are based on the latest saved records from the database.
            const refreshed = await loadBatchDetails(batch.id);

            let refreshedBatch = (
                refreshed &&
                selectedBatch &&
                number(selectedBatch.id) === number(batch.id)
            )
                ? selectedBatch
                : batch;

            let refreshedEgg = Array.isArray(refreshedBatch.eggs)
                ? refreshedBatch.eggs.find(
                    item => number(item.id) === number(egg.id)
                )
                : null;

            // Keep the interface accurate even if the status update succeeds
            // but the follow-up batch refresh temporarily fails.
            if (!refreshed || !refreshedEgg) {
                const batchEggs = Array.isArray(batch.eggs)
                    ? batch.eggs
                    : [];

                refreshedEgg = batchEggs.find(
                    item => number(item.id) === number(egg.id)
                ) || egg;

                refreshedEgg.status = newStatus;

                if (!batchEggs.includes(refreshedEgg)) {
                    batchEggs.push(refreshedEgg);
                }

                batch.eggs = batchEggs;
                batch.incubating_count = batchEggs.filter(
                    item => item.status === "incubating"
                ).length;
                batch.hatched_count = batchEggs.filter(
                    item => item.status === "hatched"
                ).length;
                batch.removed_count = batchEggs.filter(
                    item => item.status === "removed"
                ).length;
                batch.archived_count = batchEggs.filter(
                    item => item.status === "archived"
                ).length;

                renderBatchDetails(batch);
                refreshedBatch = batch;
            }

            const refreshedTriggerSelector =
                `[data-egg-id="${number(egg.id)}"][data-batch-id="${number(batch.id)}"]`;

            const refreshedTrigger =
                $(triggerContainerId)?.querySelector(refreshedTriggerSelector) ||
                document.querySelector(refreshedTriggerSelector);

            showEggDetails(
                refreshedEgg,
                refreshedBatch,
                refreshedTrigger || trigger,
                `Egg status updated to ${statusLabel(newStatus)}.`,
                "success"
            );

        } catch (error) {
            console.error("Egg status update error:", error);

            statusSelect.disabled = false;
            saveButton.disabled = false;
            saveButton.textContent = "Save Status Changes";

            feedback.textContent = error.message;
            feedback.className = "egg-status-feedback error";
        }
    }

    function handleEggSlotClick(event) {
        const button = event.target.closest?.("[data-egg-id]");

        if (!button) return;

        const eggId = number(button.dataset.eggId);
        const position = number(button.dataset.eggPosition);
        const batchId = number(button.dataset.batchId);

        const batch = selectedBatch &&
            number(selectedBatch.id) === batchId
            ? selectedBatch
            : null;

        if (!batch) {
            console.warn("Unable to open egg details: selected batch is not loaded.");
            return;
        }

        const eggs = Array.isArray(batch.eggs) ? batch.eggs : [];
        const egg = eggs.find(item => number(item.id) === eggId) ||
            eggs.find(item => number(item.position) === position);

        if (!egg) {
            console.warn("Unable to find the selected egg record.", {
                eggId,
                position,
                batchId
            });
            return;
        }

        showEggDetails(egg, batch, button);
    }

    document.addEventListener("click", handleEggSlotClick);

    function renderEggManagement(batch) {
        const empty = $("egg-management-empty");
        const content = $("egg-management-content");

        if (!batch) {
            if (empty) empty.hidden = false;
            if (content) content.hidden = true;
            return;
        }

        const eggs = Array.isArray(batch.eggs) ? batch.eggs : [];

        const byPosition = new Map(
            eggs.map(egg => [number(egg.position), egg])
        );

        const slots = Array.from({ length: 30 }, (_, index) => {
            const position = index + 1;
            const egg = byPosition.get(position);

            if (egg) {
                return eggSlotMarkup(egg);
            }

            return `
                <div class="egg-slot egg-empty"
                     title="Position ${position}: no egg record">

                    <span class="egg-position">
                        ${String(position).padStart(2, "0")}
                    </span>

                    <span class="egg-status-text">Unused</span>

                </div>`;
        }).join("");

        $("egg-management-batch").textContent =
            batch.batch_code || "Selected batch";

        $("egg-management-day").textContent =
            `Day ${number(batch.incubation_day)}`;

        $("egg-management-total").textContent =
            `${eggs.length} / 30 eggs registered`;

        $("egg-management-grid").innerHTML = slots;

        if (empty) empty.hidden = true;
        if (content) content.hidden = false;
    }

    function renderBatchDetails(batch) {
        if (!batchDetail) return;

        selectedBatch = batch;

        const eggs = Array.isArray(batch.eggs) ? batch.eggs : [];
        const grid = eggs.map(egg => eggSlotMarkup(egg, batch)).join("");

        batchDetail.innerHTML = `
            <div class="selected-batch-details">

                <div class="selected-batch-header">
                    <div>
                        <span class="detail-eyebrow">SELECTED INCUBATION BATCH</span>
                        <h3>${escapeHTML(batch.batch_code)}</h3>
                    </div>

                    <span class="status-badge status-${statusClass(batch.status)}">
                        ${statusLabel(batch.status)}
                    </span>
                </div>

                <div class="incubation-day-display">
                    <div>
                        <span>Current Incubation Day</span>
                        <strong>Day ${number(batch.incubation_day)}</strong>
                    </div>

                    <div class="day-display-side">
                        <span>Original Start Date</span>
                        <strong>${formatDate(batch.start_date)}</strong>
                    </div>
                </div>

                <div class="detail-stat-grid">
                    <div class="detail-stat">
                        <span>Registered Eggs</span>
                        <strong>${number(batch.egg_count)}</strong>
                    </div>

                    <div class="detail-stat">
                        <span>Incubating</span>
                        <strong>${number(batch.incubating_count)}</strong>
                    </div>

                    <div class="detail-stat">
                        <span>Hatched</span>
                        <strong>${number(batch.hatched_count)}</strong>
                    </div>

                    <div class="detail-stat">
                        <span>Removed</span>
                        <strong>${number(batch.removed_count)}</strong>
                    </div>
                </div>

                <div class="egg-tray-heading">
                    <div>
                        <h4>Egg Tray Overview</h4>
                        <p>Individual egg positions in this batch</p>
                    </div>

                    <span class="tray-capacity">${eggs.length} / 30</span>
                </div>

                ${
                    eggs.length
                        ? `<div class="egg-grid">${grid}</div>`
                        : `<div class="empty-state compact-empty"><p>No individual egg records found.</p></div>`
                }

                <div class="egg-legend">
                    <span><i class="legend-dot legend-incubating"></i>Incubating</span>
                    <span><i class="legend-dot legend-hatched"></i>Hatched</span>
                    <span><i class="legend-dot legend-removed"></i>Removed</span>
                    <span><i class="legend-dot legend-archived"></i>Archived</span>
                </div>

            </div>`;

        renderEggManagement(batch);
        updateOverview();
    }

    async function loadBatchDetails(id) {
        if (!batchDetail) return false;

        try {
            batchDetail.innerHTML =
                `<div class="loading-state">Loading batch details...</div>`;

            const response = await fetch(
                `/api/batches/${encodeURIComponent(id)}`,
                {
                    method: "GET",
                    headers: {
                        "Accept": "application/json"
                    },
                    cache: "no-store"
                }
            );

            const data = await response.json();

            if (!response.ok || !data.success) {
                throw new Error(
                    data.error || "Unable to retrieve batch details."
                );
            }

            selectedBatchId = data.batch.id;

            renderBatchDetails(data.batch);
            renderBatchList();

            return true;

        } catch (error) {
            console.error("Batch detail error:", error);

            batchDetail.innerHTML = `
                <div class="empty-state">
                    <h4>Unable to Load Batch</h4>
                    <p>${escapeHTML(error.message)}</p>
                </div>`;

            selectedBatch = null;
            renderEggManagement(null);

            return false;
        }
    }

    async function loadBatches(preferredId = null) {
        if (batchList) {
            batchList.innerHTML =
                `<div class="loading-state">Loading incubation batches...</div>`;
        }

        try {
            const response = await fetch("/api/batches", {
                method: "GET",
                headers: {
                    "Accept": "application/json"
                },
                cache: "no-store"
            });

            const data = await response.json();

            if (!response.ok || !data.success) {
                throw new Error(
                    data.error || "Unable to retrieve incubation batches."
                );
            }

            batches = Array.isArray(data.batches)
                ? data.batches
                : [];

            if (!batches.length) {
                selectedBatchId = null;
                selectedBatch = null;

                renderBatchList();
                renderEmptyBatchDetails();
                renderEggManagement(null);
                updateOverview();

                return;
            }

            let selected = preferredId !== null
                ? batches.find(
                    batch => String(batch.id) === String(preferredId)
                )
                : null;

            if (!selected && selectedBatchId !== null) {
                selected = batches.find(
                    batch => String(batch.id) === String(selectedBatchId)
                );
            }

            if (!selected) {
                selected = batches.find(
                    batch => batch.status === "active"
                );
            }

            if (!selected) {
                selected = batches[0];
            }

            selectedBatchId = selected.id;

            renderBatchList();
            updateOverview();

            await loadBatchDetails(selected.id);

        } catch (error) {
            console.error("Batch loading error:", error);

            batches = [];
            selectedBatch = null;

            if (batchCount) {
                batchCount.textContent = "Unable to retrieve batches";
            }

            if (batchList) {
                batchList.innerHTML = `
                    <div class="empty-state">
                        <h4>Connection Error</h4>
                        <p>${escapeHTML(error.message)}</p>
                    </div>`;
            }

            renderEmptyBatchDetails();
            renderEggManagement(null);
            updateOverview();
        }
    }

    batchList?.addEventListener("click", event => {
        const button = event.target.closest("[data-batch-id]");

        if (!button) return;

        const id = Number(button.dataset.batchId);

        if (!Number.isInteger(id)) return;

        selectedBatchId = id;

        renderBatchList();
        loadBatchDetails(id);
    });

    // ---------------- Create batch ----------------

    batchForm?.addEventListener("submit", async event => {
        event.preventDefault();
        clearFeedback();

        const batchCode = $("batch-code").value.trim();
        const eggCount = Number($("egg-count").value);
        const notes = $("batch-notes").value.trim();
        const method = startMethod.value;

        if (!batchCode) {
            return showFeedback("Please enter a batch code.", "error");
        }

        if (!Number.isInteger(eggCount) || eggCount < 1 || eggCount > 30) {
            return showFeedback(
                "Egg quantity must be between 1 and 30.",
                "error"
            );
        }

        const payload = {
            batch_code: batchCode,
            egg_count: eggCount,
            notes: notes || null
        };

        if (method === "start_date") {
            const startDate = startDateInput.value;

            if (!startDate) {
                return showFeedback(
                    "Please select an incubation start date.",
                    "error"
                );
            }

            if (startDate > localDateString()) {
                return showFeedback(
                    "Incubation start date cannot be in the future.",
                    "error"
                );
            }

            payload.start_date = startDate;

        } else {
            const value = completedDaysInput.value.trim();
            const days = Number(value);

            if (
                value === "" ||
                !Number.isInteger(days) ||
                days < 0
            ) {
                return showFeedback(
                    "Enter a valid number of completed incubation days.",
                    "error"
                );
            }

            payload.completed_days = days;
        }

        submitBatchButton.disabled = true;
        submitBatchButton.textContent = "Creating Batch...";

        try {
            const response = await fetch("/api/batches", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "Accept": "application/json"
                },
                body: JSON.stringify(payload)
            });

            const data = await response.json();

            if (!response.ok || !data.success) {
                throw new Error(
                    data.error || "Unable to create incubation batch."
                );
            }

            batchForm.reset();

            initializeStartDate();
            updateStartingMethod();

            batchFormPanel.hidden = true;

            await loadBatches(data.batch.id);

            showFeedback(
                `Batch ${data.batch.batch_code} was created successfully.`,
                "success"
            );

            console.log("New incubation batch:", data.batch);

        } catch (error) {
            console.error("Batch creation error:", error);
            showFeedback(error.message, "error");

        } finally {
            submitBatchButton.disabled = false;
            submitBatchButton.textContent = "Create Batch";
        }
    });

    $("refresh-batches")?.addEventListener("click", () => {
        loadBatches(selectedBatchId);
    });

    // ---------------- Initialize ----------------

    initializeStartDate();
    updateStartingMethod();

    setActivePage("overview");

    checkSystemHealth();
    checkControllerHardwareStatus();
    loadBatches();

    window.setInterval(checkSystemHealth, 30000);
    window.setInterval(checkControllerHardwareStatus, 5000);
});