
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
        "/static/css/candling-camera.css?v=3";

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


    // ==========================================
    // CAMERA STATE
    // ==========================================

    let capturing = false;

    let cameraState = "idle";

    let streamId = null;

    let stopPromise = null;

    let cancelStart = false;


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
    // CAMERA CONTROL STATES
    // ==========================================

    function updateCameraControls() {

        const starting = cameraState === "starting";

        const connecting = cameraState === "connecting";

        const live = cameraState === "live";

        const stopping = cameraState === "stopping";

        const releaseError = cameraState === "error";

        const busy = capturing || starting || stopping;

        captureButton.disabled = busy || releaseError;

        startPreviewButton.disabled =
            capturing || cameraState !== "idle";

        stopPreviewButton.disabled =
            capturing || !(connecting || live || releaseError);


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


    console.log(
        "SmartHatchML automated candling camera initialized with live preview."
    );

});
