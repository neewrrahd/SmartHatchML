
/* SmartHatchML automated candling camera integration. */

document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    // ==========================================
    // ELEMENTS
    // ==========================================

    const page = document.querySelector(
        '[data-page-panel="candling"]'
    );

    const toolbar = page?.querySelector(
        ".candling-toolbar"
    );

    const batchSelect = document.getElementById(
        "candling-batch-select"
    );

    if (!page || !toolbar || !batchSelect) {

        console.error(
            "SmartHatchML camera: Candling interface not found."
        );

        return;
    }

    if (document.getElementById("candling-camera-capture")) {
        return;
    }

    // ==========================================
    // LOAD CAMERA STYLESHEET
    // ==========================================

    const stylesheet = document.createElement("link");

    stylesheet.rel = "stylesheet";

    stylesheet.href =
        "/static/css/candling-camera.css?v=4";

    document.head.appendChild(stylesheet);

    // ==========================================
    // CREATE CAMERA INTERFACE
    // ==========================================

    const panel = document.createElement("section");

    panel.className = "panel candling-camera-panel";

    panel.innerHTML = `

        <div class="panel-heading">

            <div>
                <h3>Automated Candling Capture</h3>

                <p>
                    Preview the egg tray through the Raspberry Pi
                    webcam before capturing and analyzing it.
                </p>
            </div>

            <span class="panel-tag">
                CAMERA INPUT
            </span>

        </div>


        <!-- LIVE CAMERA PREVIEW -->

        <div class="candling-camera-preview">

            <div class="candling-camera-preview-heading">

                <div>
                    <strong>Live Camera Preview</strong>

                    <small>
                        Inspect egg positioning and illumination
                        before capturing.
                    </small>
                </div>

                <span
                    id="candling-camera-live-indicator"
                    class="candling-camera-live-indicator"
                    hidden
                >
                    <span></span>
                    LIVE
                </span>

            </div>


            <div class="candling-camera-preview-frame">

                <img
                    id="candling-camera-preview-image"
                    alt="Live UGREEN webcam preview"
                    hidden
                >

                <div
                    id="candling-camera-preview-placeholder"
                    class="candling-camera-preview-placeholder"
                >

                    <div class="candling-camera-preview-icon">
                        ◉
                    </div>

                    <strong>Camera preview is off</strong>

                    <small>
                        Select Start Preview to view the egg tray.
                    </small>

                </div>

            </div>


            <div class="candling-camera-preview-controls">

                <div class="candling-camera-preview-information">

                    <strong id="candling-camera-preview-status">
                        Preview stopped
                    </strong>

                    <small>
                        1280 × 720 · 10 FPS · MJPEG
                    </small>

                </div>


                <div class="candling-camera-preview-actions">

                    <button
                        class="button button-secondary"
                        id="candling-camera-start-preview"
                        type="button"
                    >
                        Start Preview
                    </button>

                    <button
                        class="button button-secondary"
                        id="candling-camera-stop-preview"
                        type="button"
                        disabled
                    >
                        Stop Preview
                    </button>

                </div>

            </div>

        </div>



        <!-- CAMERA SETTINGS -->

        <section
            class="candling-camera-settings"
            aria-labelledby="candling-camera-settings-title"
        >

            <div class="candling-camera-settings-heading">

                <div>
                    <span class="candling-camera-settings-eyebrow">
                        IMAGE TUNING
                    </span>

                    <h4 id="candling-camera-settings-title">
                        Camera Settings
                    </h4>

                    <p>
                        Adjust the UGREEN webcam's hardware parameters
                        for clearer and more consistent candling images.
                    </p>
                </div>

                <span
                    id="candling-camera-settings-status"
                    class="candling-camera-settings-status"
                    data-state="loading"
                    role="status"
                    aria-live="polite"
                >
                    Loading settings...
                </span>

            </div>

            <div class="candling-camera-settings-notice">
                <strong>Camera access note</strong>
                <span>
                    SmartHatchML applies the UGREEN webcam driver's reported
                    defaults at application startup. Manual adjustments remain
                    active until the next restart. Restore Defaults returns to
                    the same baseline.
                </span>
            </div>

            <div
                id="candling-camera-settings-grid"
                class="candling-camera-settings-grid"
            >
                <div class="candling-camera-settings-loading">
                    Retrieving camera capabilities and current settings...
                </div>
            </div>

            <div class="candling-camera-settings-footer">

                <small id="candling-camera-settings-help">
                    Changes are staged until you select Apply Settings.
                </small>

                <div class="candling-camera-settings-actions">

                    <button
                        class="button button-secondary"
                        id="candling-camera-settings-refresh"
                        type="button"
                    >
                        Refresh
                    </button>

                    <button
                        class="button button-secondary"
                        id="candling-camera-settings-reset"
                        type="button"
                        disabled
                    >
                        Restore Defaults
                    </button>

                    <button
                        class="button button-primary"
                        id="candling-camera-settings-apply"
                        type="button"
                        disabled
                    >
                        Apply Settings
                    </button>

                </div>

            </div>

        </section>


        <!-- CAMERA INFORMATION AND CAPTURE -->

        <div class="candling-camera-layout">

            <div class="candling-camera-device">

                <div class="candling-camera-symbol">
                    <span aria-hidden="true">◉</span>
                </div>

                <div class="candling-camera-information">

                    <strong>UGREEN USB Webcam</strong>

                    <small>
                        /dev/video0 · 1920 × 1080 · MJPEG
                    </small>

                    <small id="candling-camera-status">
                        Ready for camera capture
                    </small>

                </div>

                <span
                    id="candling-camera-badge"
                    class="candling-camera-badge"
                >
                    SERVER CAMERA
                </span>

            </div>


            <div class="candling-camera-actions">

                <button
                    class="button button-primary"
                    id="candling-camera-capture"
                    type="button"
                >
                    <span aria-hidden="true">📷</span>
                    Capture and Analyze
                </button>

                <small id="candling-camera-help">
                    Select an active incubation batch before capturing.
                </small>

            </div>

        </div>


        <!-- FEEDBACK -->

        <div
            id="candling-camera-feedback"
            class="candling-camera-feedback"
            role="status"
            aria-live="polite"
            hidden
        ></div>

    `;

    toolbar.insertAdjacentElement(
        "afterend",
        panel
    );


    // ==========================================
    // ELEMENT REFERENCES
    // ==========================================

    const captureButton = document.getElementById(
        "candling-camera-capture"
    );

    const startPreviewButton = document.getElementById(
        "candling-camera-start-preview"
    );

    const stopPreviewButton = document.getElementById(
        "candling-camera-stop-preview"
    );

    const previewImage = document.getElementById(
        "candling-camera-preview-image"
    );

    const previewPlaceholder = document.getElementById(
        "candling-camera-preview-placeholder"
    );

    const previewStatus = document.getElementById(
        "candling-camera-preview-status"
    );

    const liveIndicator = document.getElementById(
        "candling-camera-live-indicator"
    );

    const cameraStatus = document.getElementById(
        "candling-camera-status"
    );

    const cameraBadge = document.getElementById(
        "candling-camera-badge"
    );

    const cameraHelp = document.getElementById(
        "candling-camera-help"
    );

    const feedback = document.getElementById(
        "candling-camera-feedback"
    );

    const refreshButton = document.getElementById(
        "candling-refresh"
    );

    const refreshReviewsButton = document.getElementById(
        "candling-refresh-reviews"
    );

    const sessionList = document.getElementById(
        "candling-session-list"
    );

    const cameraSettingsGrid = document.getElementById(
        "candling-camera-settings-grid"
    );

    const cameraSettingsStatus = document.getElementById(
        "candling-camera-settings-status"
    );

    const cameraSettingsHelp = document.getElementById(
        "candling-camera-settings-help"
    );

    const cameraSettingsRefreshButton = document.getElementById(
        "candling-camera-settings-refresh"
    );

    const cameraSettingsResetButton = document.getElementById(
        "candling-camera-settings-reset"
    );

    const cameraSettingsApplyButton = document.getElementById(
        "candling-camera-settings-apply"
    );


    // ==========================================
    // CAMERA STATE
    // ==========================================

    let capturing = false;

    let cameraState = "idle";

    let streamId = null;

    let stopPromise = null;

    let cancelStart = false;

    // Camera settings are maintained separately from the preview state.
    // Draft values are not sent to the hardware until Apply Settings.
    let cameraCapabilities = null;

    let appliedCameraSettings = null;

    let draftCameraSettings = null;

    let cameraSettingsLoaded = false;

    let cameraSettingsBusy = false;

    // True when the operator has staged the complete driver-reported
    // default profile. This uses the dedicated backend reset operation
    // so inactive dependent controls are restored safely as well.
    let restoreDefaultsPending = false;


    function createStreamId() {

        if (
            window.crypto &&
            typeof window.crypto.randomUUID === "function"
        ) {
            return window.crypto.randomUUID().replace(/-/g, "");
        }

        return (
            "stream_" +
            Date.now().toString(36) +
            "_" +
            Math.random().toString(36).slice(2) +
            Math.random().toString(36).slice(2)
        );

    }


    async function parseCameraResponse(response) {

        let data;

        try {
            data = await response.json();
        } catch {
            throw new Error(
                "The camera service returned an invalid response."
            );
        }

        if (!response.ok || !data.success) {
            throw new Error(
                data.error ||
                `Camera request failed with HTTP ${response.status}.`
            );
        }

        return data;

    }


    async function requestCameraStop(id) {

        if (!id) {
            return {
                success: true,
                stopped: false
            };
        }

        const response = await fetch(
            "/api/candling/camera/stop",
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "Accept": "application/json"
                },
                body: JSON.stringify({
                    stream_id: id
                }),
                cache: "no-store"
            }
        );

        return parseCameraResponse(response);

    }

    // ==========================================
    // FEEDBACK
    // ==========================================

    function setCameraFeedback(
        message,
        type = "info"
    ) {

        feedback.textContent = message;

        feedback.hidden = false;

        feedback.dataset.state = type;

    }


    function clearCameraFeedback() {

        feedback.textContent = "";

        feedback.hidden = true;

        delete feedback.dataset.state;

    }


    // ==========================================
    // CAMERA SETTINGS DEFINITIONS
    // ==========================================

    const CAMERA_SETTING_GROUPS = [
        {
            id: "image",
            title: "Image Appearance",
            description: "Tune brightness, color, contrast, and image detail.",
            controls: [
                "brightness",
                "contrast",
                "saturation",
                "hue",
                "gamma",
                "gain",
                "sharpness",
                "backlight_compensation"
            ]
        },
        {
            id: "white-balance",
            title: "White Balance",
            description: "Control how the camera compensates for light color.",
            controls: [
                "white_balance_automatic",
                "white_balance_temperature"
            ]
        },
        {
            id: "exposure",
            title: "Exposure",
            description: "Adjust exposure behavior and frame-rate handling.",
            controls: [
                "auto_exposure",
                "exposure_time_absolute",
                "exposure_dynamic_framerate"
            ]
        },
        {
            id: "lighting",
            title: "Lighting Frequency",
            description: "Match local electrical lighting to help reduce flicker.",
            controls: [
                "power_line_frequency"
            ]
        }
    ];


    const CAMERA_SETTING_LABELS = {
        brightness: {
            label: "Brightness",
            description: "Overall light level of the image."
        },
        contrast: {
            label: "Contrast",
            description: "Difference between lighter and darker areas."
        },
        saturation: {
            label: "Saturation",
            description: "Intensity of image colors."
        },
        hue: {
            label: "Hue",
            description: "Adjust the overall color tone."
        },
        gamma: {
            label: "Gamma",
            description: "Adjust midtone brightness."
        },
        gain: {
            label: "Gain",
            description: "Sensor amplification; high values may add image noise."
        },
        sharpness: {
            label: "Sharpness",
            description: "Enhance or soften visible edge detail."
        },
        backlight_compensation: {
            label: "Backlight Compensation",
            description: "Compensate for strong light behind the subject."
        },
        white_balance_automatic: {
            label: "Automatic White Balance",
            description: "Let the camera automatically correct color temperature."
        },
        white_balance_temperature: {
            label: "White Balance Temperature",
            description: "Manual color temperature, measured in Kelvin."
        },
        auto_exposure: {
            label: "Exposure Mode",
            description: "Choose automatic or manual exposure behavior."
        },
        exposure_time_absolute: {
            label: "Exposure Time",
            description: "Manual exposure control. Available in Manual Mode."
        },
        exposure_dynamic_framerate: {
            label: "Dynamic Frame Rate",
            description: "Allow the camera frame rate to vary with exposure."
        },
        power_line_frequency: {
            label: "Power Line Frequency",
            description: "Select the local AC lighting frequency."
        }
    };


    const CAMERA_INTEGER_CONTROLS = new Set([
        "brightness",
        "contrast",
        "saturation",
        "hue",
        "gamma",
        "gain",
        "sharpness",
        "backlight_compensation",
        "white_balance_temperature",
        "exposure_time_absolute"
    ]);


    function escapeCameraHtml(value) {

        return String(value)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");

    }


    function setCameraSettingsStatus(
        message,
        state = "info"
    ) {

        cameraSettingsStatus.textContent = message;

        cameraSettingsStatus.dataset.state = state;

    }


    function getChangedCameraSettings() {

        if (
            !cameraSettingsLoaded ||
            !appliedCameraSettings ||
            !draftCameraSettings
        ) {
            return {};
        }

        const changed = {};

        Object.keys(draftCameraSettings).forEach(name => {

            const currentValue = Number(
                appliedCameraSettings[name]
            );

            const draftValue = Number(
                draftCameraSettings[name]
            );

            if (
                Number.isFinite(currentValue) &&
                Number.isFinite(draftValue) &&
                currentValue !== draftValue
            ) {
                changed[name] = draftValue;
            }

        });

        return changed;

    }


    function getCameraSettingsPayload() {

        const payload = getChangedCameraSettings();

        // The backend correctly rejects manual temperature changes
        // while automatic white balance is enabled.
        if (
            Number(draftCameraSettings?.white_balance_automatic) === 1
        ) {
            delete payload.white_balance_temperature;
        }

        // Exposure time is only writable in manual exposure mode.
        if (
            Number(draftCameraSettings?.auto_exposure) !== 1
        ) {
            delete payload.exposure_time_absolute;
        }

        return payload;

    }


    function renderCameraSettingControl(name) {

        const specification = cameraCapabilities?.[name];

        const metadata = CAMERA_SETTING_LABELS[name];

        if (
            !specification ||
            !metadata ||
            !Object.prototype.hasOwnProperty.call(
                draftCameraSettings || {},
                name
            )
        ) {
            return "";
        }

        const inputId = `candling-camera-setting-${name}`;

        const value = Number(draftCameraSettings[name]);

        const label = escapeCameraHtml(metadata.label);

        const description = escapeCameraHtml(
            metadata.description
        );


        // --------------------------------------
        // BOOLEAN CONTROL
        // --------------------------------------

        if (specification.kind === "boolean") {

            return `
                <label
                    class="candling-camera-setting candling-camera-setting-toggle"
                    for="${inputId}"
                >

                    <span class="candling-camera-setting-copy">
                        <strong>${label}</strong>
                        <small>${description}</small>
                    </span>

                    <span class="candling-camera-switch">

                        <input
                            id="${inputId}"
                            type="checkbox"
                            data-camera-control="${name}"
                            ${value === 1 ? "checked" : ""}
                        >

                        <span
                            class="candling-camera-switch-track"
                            aria-hidden="true"
                        ></span>

                    </span>

                </label>
            `;

        }


        // --------------------------------------
        // MENU CONTROL
        // --------------------------------------

        if (specification.kind === "menu") {

            const options = Array.isArray(specification.options)
                ? specification.options
                : [];

            const optionMarkup = options.map(option => {

                const optionValue = Number(option.value);

                const selected = optionValue === value
                    ? "selected"
                    : "";

                return `
                    <option
                        value="${optionValue}"
                        ${selected}
                    >
                        ${escapeCameraHtml(option.label)}
                    </option>
                `;

            }).join("");

            return `
                <div class="candling-camera-setting candling-camera-setting-select">

                    <div class="candling-camera-setting-copy">
                        <label for="${inputId}">
                            <strong>${label}</strong>
                        </label>
                        <small>${description}</small>
                    </div>

                    <select
                        id="${inputId}"
                        data-camera-control="${name}"
                    >
                        ${optionMarkup}
                    </select>

                </div>
            `;

        }


        // --------------------------------------
        // INTEGER / RANGE CONTROL
        // --------------------------------------

        if (
            specification.kind === "integer" &&
            CAMERA_INTEGER_CONTROLS.has(name)
        ) {

            const minimum = Number(specification.min);
            const maximum = Number(specification.max);

            return `
                <div class="candling-camera-setting candling-camera-setting-range">

                    <div class="candling-camera-setting-range-heading">

                        <div class="candling-camera-setting-copy">
                            <label for="${inputId}">
                                <strong>${label}</strong>
                            </label>
                            <small>${description}</small>
                        </div>

                        <output
                            class="candling-camera-setting-value"
                            data-camera-setting-output="${name}"
                            for="${inputId}"
                        >
                            ${value}
                        </output>

                    </div>

                    <input
                        id="${inputId}"
                        type="range"
                        min="${minimum}"
                        max="${maximum}"
                        step="1"
                        value="${value}"
                        data-camera-control="${name}"
                    >

                    <div class="candling-camera-range-limits">
                        <span>${minimum}</span>
                        <span>${maximum}</span>
                    </div>

                </div>
            `;

        }

        return "";

    }


    function renderCameraSettings() {

        if (
            !cameraSettingsLoaded ||
            !cameraCapabilities ||
            !draftCameraSettings
        ) {
            return;
        }

        const groupMarkup = CAMERA_SETTING_GROUPS.map(group => {

            const controlsMarkup = group.controls
                .map(renderCameraSettingControl)
                .filter(Boolean)
                .join("");

            if (!controlsMarkup) {
                return "";
            }

            return `
                <section
                    class="candling-camera-settings-group"
                    data-settings-group="${group.id}"
                >

                    <div class="candling-camera-settings-group-heading">
                        <h5>${escapeCameraHtml(group.title)}</h5>
                        <p>${escapeCameraHtml(group.description)}</p>
                    </div>

                    <div class="candling-camera-settings-fields">
                        ${controlsMarkup}
                    </div>

                </section>
            `;

        }).join("");

        cameraSettingsGrid.innerHTML = groupMarkup ||
            '<div class="candling-camera-settings-loading">No supported camera controls were returned by the camera service.</div>';

        updateCameraSettingsUI();

    }


    function updateCameraSettingsUI() {

        if (!cameraSettingsGrid) {
            return;
        }

        const isTransitioning = (
            cameraState === "starting" ||
            cameraState === "stopping" ||
            capturing ||
            cameraState === "capturing"
        );

        const changed = getChangedCameraSettings();

        const payload = getCameraSettingsPayload();

        const hasChanges = (
            restoreDefaultsPending ||
            Object.keys(changed).length > 0
        );

        const canApply = (
            restoreDefaultsPending ||
            Object.keys(payload).length > 0
        );


        cameraSettingsGrid
            .querySelectorAll("[data-camera-control]")
            .forEach(input => {

                const name = input.dataset.cameraControl;

                let dependencyDisabled = false;

                if (name === "white_balance_temperature") {
                    dependencyDisabled =
                        Number(draftCameraSettings?.white_balance_automatic) === 1;
                }

                if (name === "exposure_time_absolute") {
                    dependencyDisabled =
                        Number(draftCameraSettings?.auto_exposure) !== 1;
                }

                input.disabled = (
                    cameraSettingsBusy ||
                    isTransitioning ||
                    dependencyDisabled
                );

            });


        cameraSettingsRefreshButton.disabled = (
            cameraSettingsBusy ||
            isTransitioning
        );

        cameraSettingsResetButton.disabled = (
            !cameraSettingsLoaded ||
            cameraSettingsBusy ||
            isTransitioning
        );

        cameraSettingsApplyButton.disabled = (
            !cameraSettingsLoaded ||
            cameraSettingsBusy ||
            isTransitioning ||
            !hasChanges ||
            !canApply
        );


        if (cameraSettingsBusy) {

            cameraSettingsHelp.textContent =
                "Communicating with the camera. Please wait.";

        } else if (isTransitioning) {

            cameraSettingsHelp.textContent =
                "Camera preview or capture is changing state. Settings are temporarily unavailable.";

        } else if (
            cameraState === "live" ||
            cameraState === "connecting" ||
            cameraState === "error"
        ) {

            cameraSettingsHelp.textContent =
                "Preview is active. Applying or refreshing settings will stop the preview first.";

        } else if (hasChanges) {

            cameraSettingsHelp.textContent =
                "You have unsaved changes. Select Apply Settings to send them to the webcam.";

        } else {

            cameraSettingsHelp.textContent =
                "Changes are staged until you select Apply Settings.";

        }


        if (cameraSettingsBusy) {

            cameraSettingsStatus.textContent =
                "Communicating with camera...";

            cameraSettingsStatus.dataset.state = "loading";

        } else if (!cameraSettingsLoaded) {

            // Preserve an existing error message from the loader.
            if (
                cameraSettingsStatus.dataset.state !== "error"
            ) {
                cameraSettingsStatus.textContent =
                    "Settings unavailable";
                cameraSettingsStatus.dataset.state = "error";
            }

        } else if (hasChanges) {

            cameraSettingsStatus.textContent =
                "Unsaved changes";
            cameraSettingsStatus.dataset.state = "dirty";

        } else {

            cameraSettingsStatus.textContent =
                "Settings synchronized";
            cameraSettingsStatus.dataset.state = "success";

        }

    }


    async function loadCameraSettings() {

        if (cameraSettingsBusy) {
            return;
        }

        if (
            capturing ||
            cameraState === "starting" ||
            cameraState === "stopping"
        ) {
            setCameraSettingsStatus(
                "Wait for the camera operation to finish.",
                "error"
            );
            return;
        }

        cameraSettingsBusy = true;

        updateCameraControls();

        try {

            // The camera control API shares the physical-camera lock
            // with preview and capture. Stop an active preview first.
            if (
                streamId ||
                cameraState === "live" ||
                cameraState === "connecting" ||
                cameraState === "error"
            ) {
                await stopCameraPreview(true);
            }


            const [capabilities, currentSettings] = await Promise.all([

                fetch(
                    "/api/candling/camera/controls/capabilities",
                    {
                        method: "GET",
                        headers: {
                            "Accept": "application/json"
                        },
                        cache: "no-store"
                    }
                ).then(parseCameraResponse),

                fetch(
                    "/api/candling/camera/controls",
                    {
                        method: "GET",
                        headers: {
                            "Accept": "application/json"
                        },
                        cache: "no-store"
                    }
                ).then(parseCameraResponse)

            ]);


            if (
                !capabilities.capabilities ||
                !currentSettings.controls
            ) {
                throw new Error(
                    "The camera service returned incomplete settings data."
                );
            }


            cameraCapabilities = capabilities.capabilities;
            restoreDefaultsPending = false;

            appliedCameraSettings = {
                ...currentSettings.controls
            };

            draftCameraSettings = {
                ...currentSettings.controls
            };

            cameraSettingsLoaded = true;

            renderCameraSettings();

            setCameraSettingsStatus(
                `Settings loaded · ${currentSettings.device || "Camera"}`,
                "success"
            );

        } catch (error) {

            console.error(
                "Unable to load UGREEN camera settings:",
                error
            );

            setCameraSettingsStatus(
                error.message,
                "error"
            );

            setCameraFeedback(
                `Unable to retrieve camera settings: ${error.message}`,
                "error"
            );

            if (!cameraSettingsLoaded) {

                cameraSettingsGrid.innerHTML = `
                    <div class="candling-camera-settings-error">
                        <strong>Unable to retrieve camera settings</strong>
                        <span>${escapeCameraHtml(error.message)}</span>
                        <small>
                            Check the webcam connection and make sure
                            another application is not using it.
                        </small>
                    </div>
                `;

            }

        } finally {

            cameraSettingsBusy = false;

            updateCameraControls();

        }

    }


    function restoreCameraDefaults() {

        if (
            !cameraSettingsLoaded ||
            !cameraCapabilities ||
            !appliedCameraSettings
        ) {
            return;
        }

        const defaults = {};

        Object.entries(cameraCapabilities).forEach(
            ([name, specification]) => {

                if (
                    Object.prototype.hasOwnProperty.call(
                        specification,
                        "default"
                    )
                ) {
                    defaults[name] = Number(
                        specification.default
                    );
                }

            }
        );


        // Include every driver-reported default, including values that
        // are temporarily inactive in automatic modes. The backend reset
        // endpoint switches to manual modes, writes those values, and then
        // restores the driver's requested automatic modes.
        restoreDefaultsPending = true;

        draftCameraSettings = {
            ...appliedCameraSettings,
            ...defaults
        };

        renderCameraSettings();

        setCameraSettingsStatus(
            "Driver defaults staged · select Apply Settings to confirm",
            "dirty"
        );

    }


    async function applyCameraSettings() {

        if (
            !cameraSettingsLoaded ||
            cameraSettingsBusy ||
            capturing ||
            cameraState === "starting" ||
            cameraState === "stopping"
        ) {
            return;
        }

        const restoringDefaults = restoreDefaultsPending;
        const controls = restoringDefaults
            ? getChangedCameraSettings()
            : getCameraSettingsPayload();

        if (
            !restoringDefaults &&
            Object.keys(controls).length === 0
        ) {

            setCameraSettingsStatus(
                "There are no applicable changes to save.",
                "info"
            );

            return;

        }


        cameraSettingsBusy = true;

        updateCameraControls();

        try {

            // Applying controls requires exclusive camera access.
            // The preview is stopped automatically before the request.
            if (
                streamId ||
                cameraState !== "idle"
            ) {
                await stopCameraPreview(true);
            }


            const endpoint = restoringDefaults
                ? "/api/candling/camera/controls/defaults"
                : "/api/candling/camera/controls";

            const requestOptions = {
                method: "POST",
                headers: {
                    "Accept": "application/json"
                },
                cache: "no-store"
            };

            requestOptions.headers["Content-Type"] =
                "application/json";
            requestOptions.body = JSON.stringify({
                controls
            });

            const response = await fetch(
                endpoint,
                requestOptions
            );

            const data = await parseCameraResponse(response);

            if (!data.controls) {
                throw new Error(
                    "The camera did not return verified settings."
                );
            }


            // Use the hardware readback as the source of truth.
            appliedCameraSettings = {
                ...data.controls
            };

            draftCameraSettings = {
                ...data.controls
            };

            restoreDefaultsPending = false;

            renderCameraSettings();

            setCameraSettingsStatus(
                restoringDefaults
                    ? "Driver defaults applied and verified"
                    : "Settings applied and verified",
                "success"
            );

            setCameraFeedback(
                restoringDefaults
                    ? "The UGREEN webcam's driver-reported defaults were restored and verified. These settings will be applied again the next time SmartHatchML starts."
                    : "Camera settings were applied successfully. The updated parameters will be used for the next preview and candling capture.",
                "success"
            );

        } catch (error) {

            console.error(
                "Unable to apply UGREEN camera settings:",
                error
            );

            setCameraSettingsStatus(
                error.message,
                "error"
            );

            setCameraFeedback(
                `Unable to apply camera settings: ${error.message}`,
                "error"
            );

        } finally {

            cameraSettingsBusy = false;

            updateCameraControls();

        }

    }


    function handleCameraSettingInput(event) {

        const input = event.target.closest(
            "[data-camera-control]"
        );

        if (!input || !cameraSettingsLoaded) {
            return;
        }

        const name = input.dataset.cameraControl;

        const specification = cameraCapabilities?.[name];

        if (!specification) {
            return;
        }

        let value;

        if (specification.kind === "boolean") {
            value = input.checked ? 1 : 0;
        } else {
            value = Number(input.value);
        }

        if (!Number.isFinite(value)) {
            return;
        }

        draftCameraSettings[name] = value;

        // Keep the staged reset active. The backend merges this manual
        // edit over the complete driver-default profile.

        const output = cameraSettingsGrid.querySelector(
            `[data-camera-setting-output="${name}"]`
        );

        if (output) {
            output.textContent = String(value);
        }

        updateCameraSettingsUI();

    }


    // ==========================================
    // CAMERA CONTROL STATES
    // ==========================================

    function updateCameraControls() {

        const starting = cameraState === "starting";

        const connecting = cameraState === "connecting";

        const live = cameraState === "live";

        const stopping = cameraState === "stopping";

        const releaseError = cameraState === "error";

        const busy =
            capturing ||
            starting ||
            stopping ||
            cameraSettingsBusy;

        captureButton.disabled = busy || releaseError;

        startPreviewButton.disabled =
            capturing ||
            cameraSettingsBusy ||
            cameraState !== "idle";

        stopPreviewButton.disabled =
            capturing ||
            cameraSettingsBusy ||
            !(connecting || live || releaseError);


        captureButton.innerHTML = capturing
            ? "Processing candling image..."
            : '<span aria-hidden="true">📷</span> Capture and Analyze';


        if (capturing) {

            cameraStatus.textContent =
                "Capturing image and running ML analysis...";

            previewStatus.textContent =
                "Camera processing";

        } else if (starting) {

            cameraStatus.textContent =
                "Requesting camera access...";

            previewStatus.textContent =
                "Starting camera...";

        } else if (connecting) {

            cameraStatus.textContent =
                "Connecting to live camera...";

            previewStatus.textContent =
                "Waiting for first camera frame...";

        } else if (live) {

            cameraStatus.textContent =
                "Live preview active";

            previewStatus.textContent =
                "Live preview active";

        } else if (stopping) {

            cameraStatus.textContent =
                "Releasing camera...";

            previewStatus.textContent =
                "Stopping preview...";

        } else if (releaseError) {

            cameraStatus.textContent =
                "Camera release needs attention";

            previewStatus.textContent =
                "Retry camera release";

        } else {

            cameraStatus.textContent =
                "Camera available";

            previewStatus.textContent =
                "Preview stopped";

        }


        cameraBadge.textContent = live
            ? "LIVE PREVIEW"
            : stopping
                ? "RELEASING"
                : releaseError
                    ? "CHECK CAMERA"
                    : "SERVER CAMERA";


        liveIndicator.hidden = !live;

        updateCameraSettingsUI();

    }

    // ==========================================
    // STOP CAMERA PREVIEW
    // ==========================================

    async function stopCameraPreview(silent = false) {

        if (stopPromise) {
            return stopPromise;
        }

        const activeStreamId = streamId;

        if (!activeStreamId) {

            previewImage.removeAttribute("src");
            previewImage.hidden = true;
            previewPlaceholder.hidden = false;

            if (!capturing) {
                cameraState = "idle";
            }

            updateCameraControls();

            return {
                success: true,
                stopped: false
            };

        }


        cameraState = "stopping";


        updateCameraControls();


        stopPromise = (async () => {

            let stopError = null;

            try {

                // The backend terminates FFmpeg and releases
                // camera ownership before this request completes.

                await requestCameraStop(activeStreamId);

            } catch (error) {

                stopError = error;

            } finally {

                // Close the browser's MJPEG connection as well.
                previewImage.removeAttribute("src");

                previewImage.hidden = true;

                previewPlaceholder.hidden = false;

                if (stopError) {

                    // Keep the stream ID so the user can retry
                    // the explicit backend release operation.
                    cameraState = "error";

                } else {

                    if (streamId === activeStreamId) {
                        streamId = null;
                    }

                    cameraState = capturing
                        ? "capturing"
                        : "idle";

                }

                updateCameraControls();

                stopPromise = null;

            }


            if (stopError) {
                throw stopError;
            }

            if (!silent) {
                clearCameraFeedback();
            }

            return {
                success: true,
                stopped: true
            };

        })();


        return stopPromise;

    }


    // ==========================================
    // START CAMERA PREVIEW
    // ==========================================

    async function startCameraPreview() {

        if (
            capturing ||
            cameraState !== "idle" ||
            stopPromise
        ) {
            return;
        }

        clearCameraFeedback();

        cameraState = "starting";


        streamId = createStreamId();

        cancelStart = false;

        const requestedStreamId = streamId;


        previewImage.hidden = false;

        previewPlaceholder.hidden = true;

        updateCameraControls();


        setCameraFeedback(
            "Requesting access to the Raspberry Pi webcam...",
            "info"
        );


        try {

            const response = await fetch(
                "/api/candling/camera/start",
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        "Accept": "application/json"
                    },
                    body: JSON.stringify({
                        stream_id: requestedStreamId
                    }),
                    cache: "no-store"
                }
            );

            const data = await parseCameraResponse(response);


            // If the user navigated away while the start request
            // was pending, release the newly-created server stream.
            if (
                cancelStart ||
                streamId !== requestedStreamId
            ) {
                await requestCameraStop(requestedStreamId);

                if (streamId === requestedStreamId) {
                    streamId = null;
                    cameraState = "idle";
                    updateCameraControls();
                }

                return;
            }


            cameraState = "connecting";

            updateCameraControls();


            const streamUrl = data.stream_url ||
                `/api/candling/camera/stream?stream_id=${encodeURIComponent(requestedStreamId)}`;

            previewImage.src =
                `${streamUrl}${streamUrl.includes("?") ? "&" : "?"}t=${Date.now()}`;


            setCameraFeedback(
                "Camera started. Waiting for the live preview...",
                "info"
            );

        } catch (error) {

            // If the server started FFmpeg but the response was
            // interrupted, this explicit stop request cleans it up.

            let cleanupFailed = false;

            try {
                await requestCameraStop(requestedStreamId);
            } catch (cleanupError) {
                cleanupFailed = true;

                console.error(
                    "Camera startup cleanup failed:",
                    cleanupError
                );
            }

            previewImage.removeAttribute("src");

            previewImage.hidden = true;

            previewPlaceholder.hidden = false;

            streamId = cleanupFailed
                ? requestedStreamId
                : null;

            cameraState = cleanupFailed
                ? "error"
                : "idle";

    
            updateCameraControls();

            setCameraFeedback(
                `Unable to start camera preview: ${error.message}`,
                "error"
            );

        }

    }


    // ==========================================
    // CAMERA PREVIEW EVENTS
    // ==========================================

    previewImage.addEventListener(
        "load",
        () => {

            if (cameraState !== "connecting") {
                return;
            }

            cameraState = "live";


            updateCameraControls();

            setCameraFeedback(
                "Live camera preview is active. Check egg positioning and lighting before capturing.",
                "success"
            );

        }
    );


    previewImage.addEventListener(
        "error",
        async () => {

            if (
                cameraState === "idle" ||
                cameraState === "stopping" ||
                cameraState === "error" ||
                capturing
            ) {
                return;
            }

            const errorMessage =
                "The live camera connection was interrupted.";

            try {
                await stopCameraPreview(true);
            } catch (error) {
                console.error(
                    "Camera stream cleanup failed:",
                    error
                );
            }

            setCameraFeedback(
                `${errorMessage} Check the webcam and Flask logs, then try again.`,
                "error"
            );

        }
    );

    // ==========================================
    // WAIT FOR NEW SESSION IN HISTORY
    // ==========================================

    function waitForSessionButton(
        sessionId,
        timeoutMs = 20000
    ) {

        if (!sessionList) {
            return Promise.resolve(null);
        }

        return new Promise(resolve => {

            let observer = null;

            let timer = null;

            let finished = false;


            function findButton() {

                return Array.from(
                    sessionList.querySelectorAll(
                        "[data-candling-session-id]"
                    )
                ).find(button =>
                    Number(button.dataset.candlingSessionId) === sessionId
                ) || null;

            }


            function finish(button) {

                if (finished) return;

                finished = true;

                observer?.disconnect();

                if (timer !== null) {
                    window.clearTimeout(timer);
                }

                resolve(button);

            }


            observer = new MutationObserver(() => {

                const button = findButton();

                if (button) {
                    finish(button);
                }

            });


            observer.observe(sessionList, {
                childList: true,
                subtree: true
            });


            const existingButton = findButton();

            if (existingButton) {

                finish(existingButton);

                return;

            }


            timer = window.setTimeout(
                () => finish(null),
                timeoutMs
            );

        });

    }


    // ==========================================
    // REFRESH EXISTING DASHBOARD
    // ==========================================

    async function refreshCandlingDashboard(sessionId) {

        const sessionButtonPromise = waitForSessionButton(
            sessionId
        );


        // Existing candling.js event handlers
        // reload session history and statistics.

        refreshButton?.click();

        refreshReviewsButton?.click();


        const sessionButton = await sessionButtonPromise;


        if (sessionButton) {

            sessionButton.click();

        }


        return Boolean(sessionButton);

    }


    // ==========================================
    // CAPTURE CANDLING IMAGE
    // ==========================================

    async function captureCandlingImage() {

        if (capturing) {
            return;
        }

        clearCameraFeedback();


        // ======================================
        // VALIDATE BATCH
        // ======================================

        const batchId = batchSelect.value;


        if (!batchId) {

            setCameraFeedback(
                "Please select an incubation batch first.",
                "error"
            );

            return;

        }


        if (batchSelect.disabled) {

            setCameraFeedback(
                "Incubation batches are still loading.",
                "error"
            );

            return;

        }


        const parsedBatchId = Number(batchId);


        if (
            !Number.isInteger(parsedBatchId) ||
            parsedBatchId <= 0
        ) {

            setCameraFeedback(
                "Invalid incubation batch selection.",
                "error"
            );

            return;

        }


        // ======================================
        // PREPARE CAPTURE
        // ======================================

        capturing = true;

        cameraState = "capturing";

        updateCameraControls();

        cameraHelp.textContent =
            "Stopping the live preview and releasing the camera.";


        setCameraFeedback(
            "Preparing camera capture...",
            "info"
        );


        try {

            // ==================================
            // RELEASE LIVE CAMERA STREAM
            // ==================================

            await stopCameraPreview(true);


            setCameraFeedback(
                "Capturing the full-resolution egg tray image. YOLOv8n and MobileNetV2 processing will start automatically.",
                "info"
            );


            cameraHelp.textContent =
                "Please wait while the Raspberry Pi captures and processes the image.";


            // ==================================
            // REQUEST CAMERA CAPTURE
            // ==================================

            const response = await fetch(
                "/api/candling/camera/capture",
                {
                    method: "POST",

                    headers: {
                        "Content-Type": "application/json",
                        "Accept": "application/json"
                    },

                    body: JSON.stringify({
                        batch_id: parsedBatchId
                    }),

                    cache: "no-store"
                }
            );


            let data;

            try {

                data = await response.json();

            } catch {

                throw new Error(
                    "The server returned an invalid response."
                );

            }


            if (!response.ok || !data.success) {

                throw new Error(
                    data.error ||
                    `Camera request failed with HTTP ${response.status}.`
                );

            }


            // ==================================
            // VALIDATE SESSION RESPONSE
            // ==================================

            const session = data.session;


            if (
                !session ||
                !Number.isInteger(Number(session.id))
            ) {

                throw new Error(
                    "Camera capture succeeded, but the server did not return a valid candling session."
                );

            }


            const sessionId = Number(session.id);

            const detectionCount = Number(
                session.detection_count || 0
            );


            // ==================================
            // REFRESH DASHBOARD
            // ==================================

            setCameraFeedback(
                `Image captured successfully. Session #${sessionId} created with ${detectionCount} detected eggs. Refreshing dashboard...`,
                "success"
            );


            const sessionLoaded = await refreshCandlingDashboard(
                sessionId
            );


            if (!sessionLoaded) {

                setCameraFeedback(
                    `Session #${sessionId} was created successfully with ${detectionCount} detections. Refresh the session history to display it.`,
                    "success"
                );

            } else {

                setCameraFeedback(
                    `Candling completed successfully. Session #${sessionId} is now displayed in Detection Results.`,
                    "success"
                );

            }

        } catch (error) {

            console.error(
                "SmartHatchML camera capture error:",
                error
            );

            setCameraFeedback(
                `Camera capture failed: ${error.message}`,
                "error"
            );

        } finally {

            capturing = false;

            if (cameraState === "capturing") {
                cameraState = "idle";
            }

            updateCameraControls();

            cameraHelp.textContent =
                "Select an active incubation batch before capturing.";

        }

    }


    // ==========================================
    // EVENT LISTENERS
    // ==========================================

    startPreviewButton.addEventListener(
        "click",
        startCameraPreview
    );


    stopPreviewButton.addEventListener(
        "click",
        async () => {

            try {

                await stopCameraPreview(true);

                setCameraFeedback(
                    "Camera preview stopped. The webcam has been released.",
                    "success"
                );

            } catch (error) {

                setCameraFeedback(
                    `Unable to confirm camera release: ${error.message}`,
                    "error"
                );

            }

        }
    );


    captureButton.addEventListener(
        "click",
        captureCandlingImage
    );


    cameraSettingsGrid.addEventListener(
        "input",
        handleCameraSettingInput
    );


    cameraSettingsRefreshButton.addEventListener(
        "click",
        loadCameraSettings
    );


    cameraSettingsResetButton.addEventListener(
        "click",
        restoreCameraDefaults
    );


    cameraSettingsApplyButton.addEventListener(
        "click",
        applyCameraSettings
    );


    batchSelect.addEventListener(
        "change",
        clearCameraFeedback
    );


    // ==========================================
    // PAGE NAVIGATION CLEANUP
    // ==========================================

    document.addEventListener(
        "click",
        event => {

            const navigationButton = event.target.closest(
                "[data-page-link]"
            );

            if (
                navigationButton &&
                navigationButton.dataset.pageLink !== "candling"
            ) {

                if (cameraState === "starting") {
                    cancelStart = true;
                    return;
                }

                if (streamId) {
                    stopCameraPreview(true).catch(error => {
                        console.error(
                            "Camera navigation cleanup failed:",
                            error
                        );
                    });
                }

            }

        }
    );


    // ==========================================
    // BROWSER UNLOAD CLEANUP
    // ==========================================

    function releaseCameraOnUnload() {

        if (!streamId) {
            return;
        }

        const payload = new Blob(
            [JSON.stringify({
                stream_id: streamId
            })],
            {
                type: "application/json"
            }
        );

        // sendBeacon allows Flask to receive the stop request
        // while the browser is navigating away or closing.

        if (
            navigator.sendBeacon &&
            navigator.sendBeacon(
                "/api/candling/camera/stop",
                payload
            )
        ) {
            previewImage.removeAttribute("src");
            return;
        }

        // Fallback for browsers that reject the beacon.
        fetch(
            "/api/candling/camera/stop",
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    stream_id: streamId
                }),
                keepalive: true
            }
        ).catch(() => {});

        previewImage.removeAttribute("src");

    }


    window.addEventListener(
        "pagehide",
        releaseCameraOnUnload
    );

    // ==========================================
    // INITIALIZATION
    // ==========================================

    updateCameraControls();

    // Load supported hardware controls and current webcam values.
    loadCameraSettings();


    console.log(
        "SmartHatchML candling camera initialized with live preview and hardware settings."
    );

});
