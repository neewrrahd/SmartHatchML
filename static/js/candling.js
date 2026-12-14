/* SmartHatchML candling frontend integration. */
document.addEventListener("DOMContentLoaded", () => {
    "use strict";

    const $ = id => document.getElementById(id);

    const state = {
        batches: [],
        selectedBatchId: null,
        selectedBatch: null,
        sessions: [],
        currentSession: null,
        pendingAssignments: new Map(),
        reviews: [],
        previewUrl: null,
        uploading: false,
        savingAssignments: false
    };

    const elements = {
        feedback: $("candling-feedback"),
        batchSelect: $("candling-batch-select"),
        batchHelp: $("candling-batch-help"),
        uploadHelp: $("candling-upload-help"),
        uploadForm: $("candling-upload-form"),
        dropzone: $("candling-dropzone"),
        imageInput: $("candling-image-input"),
        uploadPreview: $("candling-upload-preview"),
        previewImage: $("candling-preview-image"),
        previewName: $("candling-preview-name"),
        previewSize: $("candling-preview-size"),
        clearImage: $("candling-clear-image"),
        uploadButton: $("candling-upload-submit"),
        refreshButton: $("candling-refresh"),
        refreshReviewsButton: $("candling-refresh-reviews"),
        sessionCount: $("candling-stat-sessions"),
        detectionCount: $("candling-stat-detections"),
        reviewCount: $("candling-stat-reviews"),
        sessionList: $("candling-session-list"),
        sessionEmpty: $("candling-session-empty"),
        sessionDetail: $("candling-session-detail"),
        sessionTitle: $("candling-session-title"),
        sessionCreated: $("candling-session-created"),
        sessionStatus: $("candling-session-status"),
        sessionCountLabel: $("candling-session-count"),
        sourceImage: $("candling-source-image"),
        annotatedCard: $("candling-annotated-card"),
        annotatedImage: $("candling-annotated-image"),
        detectionList: $("candling-detection-list"),
        detectionHelp: $("candling-detection-help"),
        assignmentProgress: $("candling-assignment-progress"),
        assignmentFooter: $("candling-assignment-footer"),
        saveAssignmentsButton: $("candling-save-assignments"),
        reviewQueueCount: $("candling-review-count"),
        reviewList: $("candling-review-list")
    };

    const MAX_UPLOAD_BYTES = 20 * 1024 * 1024;
    const ALLOWED_EXTENSIONS = [".jpg", ".jpeg", ".png"];

    // ------------------------------------------------------------
    // General helpers
    // ------------------------------------------------------------

    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, character => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#039;"
        })[character]);
    }

    function safeNumber(value) {
        const parsed = Number(value);
        return Number.isFinite(parsed) ? parsed : 0;
    }

    function formatPercent(value) {
        if (value === null || value === undefined || value === "") {
            return "—";
        }

        const parsed = Number(value);

        if (!Number.isFinite(parsed)) {
            return "—";
        }

        return `${Math.round(parsed * 100)}%`;
    }

    function formatFileSize(bytes) {
        if (!Number.isFinite(bytes) || bytes < 0) return "Unknown size";
        if (bytes < 1024 * 1024) {
            return `${Math.max(1, Math.round(bytes / 1024))} KB`;
        }

        return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
    }

    function formatDateTime(value) {
        if (!value) return "Date not available";

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {
            return "Date not available";
        }

        return date.toLocaleString("en-PH", {
            year: "numeric",
            month: "short",
            day: "numeric",
            hour: "numeric",
            minute: "2-digit"
        });
    }

    function classificationLabel(value) {
        const normalized = String(value || "").trim().toLowerCase();

        if (normalized === "fertile") return "Fertile";
        if (normalized === "infertile") return "Infertile";

        return "Not classified";
    }

    function classificationClass(value) {
        const normalized = String(value || "").trim().toLowerCase();

        if (normalized === "fertile") return "fertile";
        if (normalized === "infertile") return "infertile";

        return "";
    }

    function sessionStatusLabel(status) {
        return ({
            pending_assignment: "Pending assignment",
            partially_assigned: "Partially assigned",
            assigned: "Assigned",
            failed: "Failed",
            no_detections: "No eggs detected"
        })[status] || "Unknown status";
    }

    function sessionStatusBadgeClass(status) {
        return ({
            assigned: "status-success",
            failed: "status-removed",
            no_detections: "status-unknown"
        })[status] || "status-pending";
    }

    function sessionHistoryStatusClass(status) {
        return status === "no_detections"
            ? "status-unknown"
            : status;
    }

    function sessionAssignmentSummary(session) {
        if (session.status === "failed") {
            return "Processing failed";
        }

        if (
            session.status === "no_detections" ||
            safeNumber(session.detection_count) === 0
        ) {
            return "No eggs detected";
        }

        return (
            `${safeNumber(session.assigned_count)} / ` +
            `${safeNumber(session.detection_count)} assigned`
        );
    }

    function setFeedback(message, type = "info") {
        if (!elements.feedback) return;

        elements.feedback.textContent = message;
        elements.feedback.className = `candling-feedback ${type}`;
        elements.feedback.hidden = false;
    }

    function clearFeedback() {
        if (!elements.feedback) return;

        elements.feedback.textContent = "";
        elements.feedback.className = "candling-feedback";
        elements.feedback.hidden = true;
    }

    async function requestJSON(url, options = {}) {
        const headers = new Headers(options.headers || {});
        headers.set("Accept", "application/json");

        const response = await fetch(url, {
            ...options,
            headers,
            cache: "no-store"
        });

        let data = null;
        const contentType = response.headers.get("content-type") || "";

        if (contentType.includes("application/json")) {
            data = await response.json();
        }

        if (!response.ok || (data && data.success === false)) {
            throw new Error(
                (data && (data.error || data.message)) ||
                `Request failed with status ${response.status}.`
            );
        }

        return data || {};
    }

    function updateStatistics() {
        if (elements.sessionCount) {
            elements.sessionCount.textContent = String(state.sessions.length);
        }

        const detections = state.sessions.reduce(
            (total, session) => total + safeNumber(session.detection_count),
            0
        );

        if (elements.detectionCount) {
            elements.detectionCount.textContent = String(detections);
        }

        if (elements.reviewCount) {
            elements.reviewCount.textContent = String(state.reviews.length);
        }

        if (elements.reviewQueueCount) {
            elements.reviewQueueCount.textContent =
                `${state.reviews.length} pending`;
            elements.reviewQueueCount.className =
                `status-badge ${state.reviews.length ? "status-pending" : "status-success"}`;
        }
    }

    function selectedBatchIsActive() {
        return Boolean(
            state.selectedBatch &&
            state.selectedBatch.status === "active"
        );
    }

    // ------------------------------------------------------------
    // Batch selection
    // ------------------------------------------------------------

    function renderBatchOptions() {
        if (!elements.batchSelect) return;

        if (!state.batches.length) {
            elements.batchSelect.innerHTML =
                '<option value="">No incubation batches available</option>';
            elements.batchSelect.disabled = true;
            state.selectedBatch = null;
            state.selectedBatchId = null;

            if (elements.batchHelp) {
                elements.batchHelp.textContent =
                    "Create an incubation batch before starting a candling session.";
            }

            updateUploadButton();
            return;
        }

        const previous = state.batches.find(
            batch => String(batch.id) === String(state.selectedBatchId)
        );

        const chosen = previous ||
            state.batches.find(batch => batch.status === "active") ||
            state.batches[0];

        state.selectedBatch = chosen;
        state.selectedBatchId = chosen.id;

        elements.batchSelect.innerHTML = state.batches.map(batch => {
            const status = batch.status === "active"
                ? "Active"
                : batch.status === "completed"
                    ? "Completed"
                    : "Archived";

            return `
                <option value="${safeNumber(batch.id)}">
                    ${escapeHTML(batch.batch_code)} · ${status} · ${safeNumber(batch.egg_count)} eggs
                </option>`;
        }).join("");

        elements.batchSelect.value = String(chosen.id);
        elements.batchSelect.disabled = false;

        if (elements.batchHelp) {
            elements.batchHelp.textContent = selectedBatchIsActive()
                ? `${safeNumber(chosen.egg_count)} registered eggs · Day ${safeNumber(chosen.incubation_day)} · Ready for candling`
                : "This batch is not active. Select an active batch to create a new candling session.";
        }

        if (elements.uploadHelp) {
            elements.uploadHelp.textContent = selectedBatchIsActive()
                ? "Upload a clear JPG or PNG image. The existing YOLOv8n and MobileNetV2 pipeline will process it."
                : "New candling sessions are only available for active incubation batches.";
        }

        updateUploadButton();
    }

    async function loadBatches() {
        try {
            const data = await requestJSON("/api/batches");
            state.batches = Array.isArray(data.batches) ? data.batches : [];

            renderBatchOptions();

            if (!state.selectedBatch) {
                state.currentSession = null;
                state.sessions = [];
                state.reviews = [];
                state.pendingAssignments.clear();

                renderSessionHistory();
                renderSessionEmpty();
                renderReviewQueue();
                updateStatistics();
                return;
            }

            await Promise.all([
                loadSessions(),
                loadReviews()
            ]);

        } catch (error) {
            console.error("Candling batch loading error:", error);

            state.batches = [];
            state.selectedBatch = null;
            state.selectedBatchId = null;

            renderBatchOptions();
            renderSessionHistory();
            renderSessionEmpty();

            state.reviews = [];
            renderReviewQueue();
            updateStatistics();

            setFeedback(
                `Unable to load incubation batches: ${error.message}`,
                "error"
            );
        }
    }

    async function handleBatchChange() {
        const id = Number(elements.batchSelect?.value);

        state.selectedBatch = state.batches.find(
            batch => Number(batch.id) === id
        ) || null;

        state.selectedBatchId = state.selectedBatch
            ? state.selectedBatch.id
            : null;

        state.currentSession = null;
        state.pendingAssignments.clear();

        renderBatchOptions();
        renderSessionEmpty();

        await Promise.all([
            loadSessions(),
            loadReviews()
        ]);
    }

    // ------------------------------------------------------------
    // Session history and session details
    // ------------------------------------------------------------

    function renderSessionHistory() {
        if (!elements.sessionList) return;

        if (!state.selectedBatch) {
            elements.sessionList.innerHTML = `
                <div class="empty-state compact-empty">
                    <div class="empty-state-icon">◈</div>
                    <h4>No batch selected</h4>
                    <p>Select an incubation batch to view its candling history.</p>
                </div>`;
            return;
        }

        if (!state.sessions.length) {
            elements.sessionList.innerHTML = `
                <div class="empty-state compact-empty">
                    <div class="empty-state-icon">◷</div>
                    <h4>No candling sessions yet</h4>
                    <p>Upload the first candling image for ${escapeHTML(state.selectedBatch.batch_code)}.</p>
                </div>`;
            return;
        }

        elements.sessionList.innerHTML = state.sessions.map(session => {
            const selected = state.currentSession &&
                Number(state.currentSession.id) === Number(session.id);

            return `
                <button
                    type="button"
                    class="candling-session-item ${selected ? "selected" : ""}"
                    data-candling-session-id="${safeNumber(session.id)}"
                    aria-pressed="${Boolean(selected)}"
                >
                    <span class="candling-session-item-main">
                        <strong>Session #${safeNumber(session.id)}</strong>
                        <small>${escapeHTML(formatDateTime(session.created_at))}</small>
                    </span>
                    <span class="candling-session-item-meta">
                        <span class="candling-status ${escapeHTML(sessionHistoryStatusClass(session.status))}">
                            ${escapeHTML(sessionStatusLabel(session.status))}
                        </span>
                        <small>${escapeHTML(sessionAssignmentSummary(session))}</small>
                    </span>
                </button>`;
        }).join("");
    }

    function renderSessionEmpty() {
        state.currentSession = null;
        state.pendingAssignments.clear();

        if (elements.sessionEmpty) {
            elements.sessionEmpty.hidden = false;
        }

        if (elements.sessionDetail) {
            elements.sessionDetail.hidden = true;
        }

        if (elements.assignmentFooter) {
            elements.assignmentFooter.hidden = true;
        }

        renderSessionHistory();
    }

    async function loadSessions() {
        if (!state.selectedBatchId) {
            state.sessions = [];
            renderSessionHistory();
            renderSessionEmpty();
            updateStatistics();
            return;
        }

        try {
            const data = await requestJSON(
                `/api/candling/sessions?batch_id=${encodeURIComponent(state.selectedBatchId)}`
            );

            state.sessions = Array.isArray(data.sessions)
                ? data.sessions
                : [];

            const currentId = state.currentSession
                ? Number(state.currentSession.id)
                : null;

            const matchingCurrent = currentId === null
                ? null
                : state.sessions.find(
                    session => Number(session.id) === currentId
                );

            if (matchingCurrent) {
                state.currentSession = matchingCurrent;
                renderSession(matchingCurrent);
            } else if (state.sessions.length) {
                renderSession(state.sessions[0]);
            } else {
                renderSessionEmpty();
            }

            renderSessionHistory();
            updateStatistics();

        } catch (error) {
            console.error("Candling session history error:", error);

            state.sessions = [];
            renderSessionHistory();
            renderSessionEmpty();
            updateStatistics();

            setFeedback(
                `Unable to retrieve candling sessions: ${error.message}`,
                "error"
            );
        }
    }

    async function loadSession(sessionId) {
        try {
            const data = await requestJSON(
                `/api/candling/sessions/${encodeURIComponent(sessionId)}`
            );

            state.currentSession = data.session;
            state.pendingAssignments.clear();

            renderSession(data.session);
            renderSessionHistory();

        } catch (error) {
            console.error("Candling session detail error:", error);

            setFeedback(
                `Unable to load candling session: ${error.message}`,
                "error"
            );
        }
    }

    function setImageSource(image, frame, url, altText) {
        if (!image || !frame) return;

        if (!url) {
            frame.hidden = true;
            return;
        }

        frame.hidden = false;
        image.alt = altText;
        image.onerror = () => {
            frame.hidden = true;
        };
        image.src = url;
    }

    function renderSession(session) {
        if (!session) {
            renderSessionEmpty();
            return;
        }

        state.currentSession = session;

        if (elements.sessionEmpty) {
            elements.sessionEmpty.hidden = true;
        }

        if (elements.sessionDetail) {
            elements.sessionDetail.hidden = false;
        }

        if (elements.sessionTitle) {
            elements.sessionTitle.textContent = `Session #${safeNumber(session.id)}`;
        }

        if (elements.sessionCreated) {
            elements.sessionCreated.textContent =
                `Created ${formatDateTime(session.created_at)}`;
        }

        if (elements.sessionStatus) {
            elements.sessionStatus.textContent =
                sessionStatusLabel(session.status);
            elements.sessionStatus.className =
                `status-badge ${sessionStatusBadgeClass(session.status)}`;
        }

        const detections = Array.isArray(session.detections)
            ? session.detections
            : [];

        const assignedCount = detections.filter(
            detection => detection.candling_result_id !== null
        ).length;

        if (elements.sessionCountLabel) {
            elements.sessionCountLabel.textContent =
                `${detections.length} detected · ${assignedCount} assigned`;
        }

        const sourceFrame = elements.sourceImage?.closest(".candling-image-card");
        setImageSource(
            elements.sourceImage,
            sourceFrame,
            session.source_image_url,
            "Original uploaded candling image"
        );

        setImageSource(
            elements.annotatedImage,
            elements.annotatedCard,
            session.annotated_image_url,
            "Annotated YOLOv8n egg detection image"
        );

        if (elements.assignmentProgress) {
            elements.assignmentProgress.textContent = detections.length
                ? `${assignedCount} / ${detections.length} assigned`
                : session.status === "failed"
                    ? "Unavailable"
                    : "No eggs to assign";
        }

        if (elements.detectionHelp) {
            if (detections.length) {
                elements.detectionHelp.textContent =
                    "Match each detected egg to its physical tray position.";
            } else if (session.status === "failed") {
                elements.detectionHelp.textContent =
                    "The candling analysis did not complete successfully. No egg assignments are available.";
            } else {
                elements.detectionHelp.textContent =
                    "The image was processed, but no eggs were detected. Check that the egg tray is clearly visible in the image before another capture.";
            }
        }

        renderDetectionCards(detections);
        renderSessionHistory();
    }

    // ------------------------------------------------------------
    // Detection cards and manual tray association
    // ------------------------------------------------------------

    function getAssignedEggIds() {
        const assigned = new Set();

        const detections = state.currentSession?.detections || [];

        detections.forEach(detection => {
            if (detection.assigned_egg?.id) {
                assigned.add(Number(detection.assigned_egg.id));
            }
        });

        return assigned;
    }

    function getReservedEggIds(exceptDetectionId) {
        const reserved = getAssignedEggIds();

        state.pendingAssignments.forEach((eggId, detectionId) => {
            if (Number(detectionId) !== Number(exceptDetectionId)) {
                reserved.add(Number(eggId));
            }
        });

        return reserved;
    }

    function renderEggOptions(detectionId, selectedEggId) {
        const eggs = Array.isArray(state.selectedBatch?.eggs)
            ? state.selectedBatch.eggs
            : [];

        const reserved = getReservedEggIds(detectionId);

        const options = eggs.map(egg => {
            const eggId = Number(egg.id);
            const isSelected = Number(selectedEggId) === eggId;
            const isReserved = reserved.has(eggId);
            const isUnavailable = egg.status !== "incubating";
            const disabled = (isReserved && !isSelected) || isUnavailable;

            let suffix = "";

            if (egg.status !== "incubating") {
                suffix = ` · ${egg.status}`;
            } else if (isReserved && !isSelected) {
                suffix = " · already selected";
            }

            return `
                <option
                    value="${eggId}"
                    ${isSelected ? "selected" : ""}
                    ${disabled ? "disabled" : ""}
                >
                    Position ${String(safeNumber(egg.position)).padStart(2, "0")} · ${escapeHTML(egg.egg_code || `Egg ${egg.position}`)}${escapeHTML(suffix)}
                </option>`;
        }).join("");

        return `<option value="">Select tray position</option>${options}`;
    }

    function renderDetectionCards(detections) {
        if (!elements.detectionList) return;

        if (!detections.length) {
            const processingFailed =
                state.currentSession?.status === "failed";

            elements.detectionList.innerHTML = `
                <div class="empty-state compact-empty">
                    <div class="empty-state-icon">${processingFailed ? "!" : "◌"}</div>
                    <h4>${processingFailed ? "Candling analysis failed" : "No eggs detected"}</h4>
                    <p>${processingFailed
                        ? "The processing pipeline did not complete successfully. Check the application logs before retrying this image."
                        : "The image was processed successfully, but the model did not identify any eggs. Verify that the egg tray is visible and properly framed before capturing another image."}</p>
                </div>`;

            if (elements.assignmentFooter) {
                elements.assignmentFooter.hidden = true;
            }

            return;
        }

        const canAssign = state.currentSession?.status !== "failed" &&
            detections.some(detection => !detection.candling_result_id);

        elements.detectionList.innerHTML = detections.map(detection => {
            const assigned = Boolean(detection.candling_result_id);
            const classification = classificationLabel(detection.classification);
            const classificationStyle = classificationClass(detection.classification);
            const crop = detection.crop_url
                ? `<img src="${escapeHTML(detection.crop_url)}" alt="Egg crop for detection ${safeNumber(detection.detection_index)}" loading="lazy">`
                : `<div class="candling-image-placeholder">No egg crop available</div>`;

            const assignment = detection.assigned_egg
                ? `
                    <div class="candling-assigned-egg">
                        Assigned to tray position ${String(safeNumber(detection.assigned_egg.position)).padStart(2, "0")}
                        ${detection.assigned_egg.egg_code ? ` · ${escapeHTML(detection.assigned_egg.egg_code)}` : ""}
                    </div>`
                : assigned
                    ? `<div class="candling-assigned-egg">Egg association saved</div>`
                    : `
                        <div class="candling-assignment-control">
                            <label for="candling-assignment-${safeNumber(detection.id)}">Physical tray position</label>
                            <select
                                id="candling-assignment-${safeNumber(detection.id)}"
                                data-candling-assignment="${safeNumber(detection.id)}"
                            >
                                ${renderEggOptions(
                                    detection.id,
                                    state.pendingAssignments.get(Number(detection.id)) || ""
                                )}
                            </select>
                        </div>`;

            return `
                <article class="candling-detection-card ${assigned ? "is-assigned" : ""}">
                    <div class="candling-detection-top">
                        <div>
                            <strong>Detection #${safeNumber(detection.detection_index)}</strong>
                            <small>YOLOv8n egg detection</small>
                        </div>
                        ${assigned
                            ? '<span class="candling-status assigned">Assigned</span>'
                            : '<span class="candling-status pending_assignment">Unassigned</span>'}
                    </div>

                    <div class="candling-detection-image">${crop}</div>

                    <div class="candling-detection-classification">
                        <span class="candling-class-label ${classificationStyle}">
                            ${escapeHTML(classification)}
                        </span>
                        ${detection.review_required
                            ? '<span class="candling-review-flag">Manual review required</span>'
                            : '<span class="candling-status assigned">Confidence accepted</span>'}
                    </div>

                    <div class="candling-detection-metrics">
                        <div class="candling-metric">
                            <span>ML confidence</span>
                            <strong>${formatPercent(detection.confidence)}</strong>
                        </div>
                        <div class="candling-metric">
                            <span>YOLO confidence</span>
                            <strong>${formatPercent(detection.yolo_confidence)}</strong>
                        </div>
                    </div>

                    ${detection.error
                        ? `<div class="candling-detection-error">${escapeHTML(detection.error)}</div>`
                        : ""}

                    ${assignment}
                </article>`;
        }).join("");

        if (elements.assignmentFooter) {
            elements.assignmentFooter.hidden = !canAssign;
        }

        if (elements.saveAssignmentsButton) {
            elements.saveAssignmentsButton.disabled =
                state.savingAssignments ||
                state.pendingAssignments.size === 0;
            elements.saveAssignmentsButton.textContent =
                state.savingAssignments
                    ? "Saving associations..."
                    : `Save Egg Associations${state.pendingAssignments.size ? ` (${state.pendingAssignments.size})` : ""}`;
        }
    }

    async function saveAssignments() {
        if (!state.currentSession) return;

        const assignments = Array.from(
            state.pendingAssignments.entries()
        ).map(([detectionId, eggId]) => ({
            detection_id: Number(detectionId),
            egg_id: Number(eggId)
        }));

        if (!assignments.length) {
            setFeedback(
                "Select at least one tray position before saving associations.",
                "error"
            );
            return;
        }

        state.savingAssignments = true;
        renderDetectionCards(state.currentSession.detections);

        try {
            const data = await requestJSON(
                `/api/candling/sessions/${encodeURIComponent(state.currentSession.id)}/assign`,
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify({ assignments })
                }
            );

            state.currentSession = data.session;
            state.pendingAssignments.clear();

            renderSession(data.session);

            await Promise.all([
                loadSessions(),
                loadReviews()
            ]);

            setFeedback(
                data.message || "Egg associations saved successfully.",
                "success"
            );

        } catch (error) {
            console.error("Candling assignment error:", error);

            setFeedback(
                `Unable to save egg associations: ${error.message}`,
                "error"
            );

        } finally {
            state.savingAssignments = false;

            if (state.currentSession) {
                renderDetectionCards(state.currentSession.detections);
            }
        }
    }

    // ------------------------------------------------------------
    // Pending manual review queue
    // ------------------------------------------------------------

    function renderReviewQueue() {
        if (!elements.reviewList) return;

        if (!state.selectedBatch) {
            elements.reviewList.innerHTML = `
                <div class="empty-state compact-empty">
                    <h4>No batch selected</h4>
                    <p>Select an incubation batch to view its pending manual reviews.</p>
                </div>`;
            updateStatistics();
            return;
        }

        if (!state.reviews.length) {
            elements.reviewList.innerHTML = `
                <div class="empty-state compact-empty">
                    <div class="empty-state-icon">✓</div>
                    <h4>No pending manual reviews</h4>
                    <p>Low-confidence results will appear here after their detections have been associated with tray positions.</p>
                </div>`;
            updateStatistics();
            return;
        }

        elements.reviewList.innerHTML = state.reviews.map(result => {
            const egg = result.egg || {};
            const batch = result.batch || {};
            const detection = result.detection || {};
            const image = detection.crop_url
                ? `<img src="${escapeHTML(detection.crop_url)}" alt="Candling crop for ${escapeHTML(egg.egg_code || `Egg ${egg.position || ""}`)}" loading="lazy">`
                : `<div class="candling-image-placeholder">Crop image unavailable</div>`;

            const resultId = safeNumber(result.id);
            const radioName = `candling-review-classification-${resultId}`;

            return `
                <article class="candling-review-card">
                    <div class="candling-review-image">${image}</div>

                    <div class="candling-review-content">
                        <div class="candling-review-header">
                            <div>
                                <strong>${escapeHTML(egg.egg_code || `Egg position ${egg.position || "—"}`)}</strong>
                                <small>${escapeHTML(batch.batch_code || "Incubation batch")} · Position ${String(safeNumber(egg.position)).padStart(2, "0")}</small>
                            </div>
                            <span class="candling-review-flag">Review required</span>
                        </div>

                        <div class="candling-review-metadata">
                            <span>Original ML result: <b>${escapeHTML(classificationLabel(result.classification))}</b></span>
                            <span>Confidence: <b>${formatPercent(result.confidence)}</b></span>
                            <span>Captured: ${escapeHTML(formatDateTime(result.captured_at))}</span>
                        </div>

                        <form class="candling-review-form" data-candling-review-form data-result-id="${resultId}">
                            <div class="candling-review-choice-group">
                                <span>Human-reviewed classification</span>
                                <div class="candling-review-choice">
                                    <label>
                                        <input type="radio" name="${radioName}" value="fertile" required>
                                        Fertile
                                    </label>
                                    <label>
                                        <input type="radio" name="${radioName}" value="infertile" required>
                                        Infertile
                                    </label>
                                </div>
                            </div>

                            <div class="candling-review-notes">
                                <label for="candling-review-notes-${resultId}">Reviewer notes (optional)</label>
                                <textarea
                                    id="candling-review-notes-${resultId}"
                                    name="reviewer_notes"
                                    rows="2"
                                    maxlength="2000"
                                    placeholder="Record the visual observations supporting your decision..."
                                ></textarea>
                            </div>

                            <button class="button button-primary candling-review-submit" type="submit">
                                Save Review
                            </button>
                        </form>
                    </div>
                </article>`;
        }).join("");

        updateStatistics();
    }

    async function loadReviews() {
        if (!state.selectedBatchId) {
            state.reviews = [];
            renderReviewQueue();
            return;
        }

        try {
            const data = await requestJSON(
                `/api/candling/reviews?batch_id=${encodeURIComponent(state.selectedBatchId)}`
            );

            state.reviews = Array.isArray(data.reviews)
                ? data.reviews
                : [];

            renderReviewQueue();

        } catch (error) {
            console.error("Candling review queue error:", error);

            state.reviews = [];

            if (elements.reviewList) {
                elements.reviewList.innerHTML = `
                    <div class="empty-state compact-empty">
                        <h4>Unable to load reviews</h4>
                        <p>${escapeHTML(error.message)}</p>
                    </div>`;
            }

            updateStatistics();
        }
    }

    async function submitManualReview(form) {
        const resultId = Number(form.dataset.resultId);

        if (!Number.isInteger(resultId) || resultId <= 0) {
            setFeedback("Invalid candling result selected for review.", "error");
            return;
        }

        const selected = form.querySelector(
            'input[type="radio"]:checked'
        );

        if (!selected) {
            setFeedback(
                "Choose Fertile or Infertile as the human-reviewed classification.",
                "error"
            );
            return;
        }

        const notes = form.querySelector(
            'textarea[name="reviewer_notes"]'
        )?.value.trim() || "";

        const submitButton = form.querySelector(
            'button[type="submit"]'
        );

        if (submitButton) {
            submitButton.disabled = true;
            submitButton.textContent = "Saving review...";
        }

        try {
            const data = await requestJSON(
                `/api/candling/results/${encodeURIComponent(resultId)}/review`,
                {
                    method: "PATCH",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify({
                        reviewed_classification: selected.value,
                        reviewer_notes: notes || null
                    })
                }
            );

            await loadReviews();

            setFeedback(
                data.message || "Manual review saved. The original ML prediction was preserved.",
                "success"
            );

        } catch (error) {
            console.error("Candling manual review error:", error);

            setFeedback(
                `Unable to save manual review: ${error.message}`,
                "error"
            );

            if (submitButton) {
                submitButton.disabled = false;
                submitButton.textContent = "Save Review";
            }
        }
    }

    // ------------------------------------------------------------
    // Image upload and preview
    // ------------------------------------------------------------

    function updateUploadButton() {
        if (!elements.uploadButton) return;

        const fileSelected = Boolean(
            elements.imageInput?.files &&
            elements.imageInput.files.length
        );

        elements.uploadButton.disabled =
            !selectedBatchIsActive() ||
            !fileSelected ||
            state.uploading;
    }

    function clearImagePreview(resetInput = true) {
        if (state.previewUrl) {
            URL.revokeObjectURL(state.previewUrl);
            state.previewUrl = null;
        }

        if (resetInput && elements.imageInput) {
            elements.imageInput.value = "";
        }

        if (elements.uploadPreview) {
            elements.uploadPreview.hidden = true;
        }

        if (elements.previewImage) {
            elements.previewImage.removeAttribute("src");
        }

        if (elements.previewName) {
            elements.previewName.textContent = "Selected image";
        }

        if (elements.previewSize) {
            elements.previewSize.textContent = "";
        }

        updateUploadButton();
    }

    function validateImageFile(file) {
        if (!file) {
            return "Choose a candling image first.";
        }

        const extension = file.name
            .slice(file.name.lastIndexOf("."))
            .toLowerCase();

        if (!ALLOWED_EXTENSIONS.includes(extension)) {
            return "Only JPG, JPEG, and PNG images are accepted.";
        }

        if (file.size > MAX_UPLOAD_BYTES) {
            return "The selected image exceeds the 20 MB upload limit.";
        }

        if (
            file.type &&
            !["image/jpeg", "image/png"].includes(file.type.toLowerCase())
        ) {
            return "The selected file must be a JPEG or PNG image.";
        }

        return null;
    }

    function showImagePreview(file) {
        const validationError = validateImageFile(file);

        if (validationError) {
            clearImagePreview();
            setFeedback(validationError, "error");
            return;
        }

        clearFeedback();

        if (state.previewUrl) {
            URL.revokeObjectURL(state.previewUrl);
        }

        state.previewUrl = URL.createObjectURL(file);

        if (elements.previewImage) {
            elements.previewImage.src = state.previewUrl;
        }

        if (elements.previewName) {
            elements.previewName.textContent = file.name;
        }

        if (elements.previewSize) {
            elements.previewSize.textContent = formatFileSize(file.size);
        }

        if (elements.uploadPreview) {
            elements.uploadPreview.hidden = false;
        }

        updateUploadButton();
    }

    async function uploadCandlingImage(event) {
        event.preventDefault();
        clearFeedback();

        const file = elements.imageInput?.files?.[0];

        const validationError = validateImageFile(file);

        if (validationError) {
            setFeedback(validationError, "error");
            return;
        }

        if (!selectedBatchIsActive()) {
            setFeedback(
                "Select an active incubation batch before uploading a candling image.",
                "error"
            );
            return;
        }

        const formData = new FormData();
        formData.append("batch_id", String(state.selectedBatchId));
        formData.append("image", file);

        state.uploading = true;
        updateUploadButton();

        if (elements.uploadButton) {
            elements.uploadButton.textContent = "Processing image...";
        }

        setFeedback(
            "The image has been uploaded. YOLOv8n detection and MobileNetV2 classification are running. Processing time depends on the Raspberry Pi workload.",
            "info"
        );

        try {
            const data = await requestJSON(
                "/api/candling/sessions",
                {
                    method: "POST",
                    body: formData
                }
            );

            state.currentSession = data.session;
            state.pendingAssignments.clear();

            clearImagePreview();

            await Promise.all([
                loadSessions(),
                loadReviews()
            ]);

            const noDetections =
                data.session?.status === "no_detections";

            setFeedback(
                data.message || (
                    noDetections
                        ? "Image processed successfully, but no eggs were detected."
                        : "Candling session created successfully."
                ),
                noDetections ? "info" : "success"
            );

        } catch (error) {
            console.error("Candling image upload error:", error);

            setFeedback(
                `Candling analysis failed: ${error.message}`,
                "error"
            );

        } finally {
            state.uploading = false;

            if (elements.uploadButton) {
                elements.uploadButton.textContent = "Run Candling Analysis";
            }

            updateUploadButton();
        }
    }

    // ------------------------------------------------------------
    // Event listeners
    // ------------------------------------------------------------

    elements.batchSelect?.addEventListener(
        "change",
        handleBatchChange
    );

    elements.refreshButton?.addEventListener(
        "click",
        async () => {
            clearFeedback();
            await loadBatches();
        }
    );

    elements.refreshReviewsButton?.addEventListener(
        "click",
        async () => {
            await loadReviews();
        }
    );

    elements.imageInput?.addEventListener("change", () => {
        const file = elements.imageInput.files?.[0];

        if (file) {
            showImagePreview(file);
        } else {
            clearImagePreview(false);
        }
    });

    elements.clearImage?.addEventListener(
        "click",
        () => clearImagePreview()
    );

    elements.uploadForm?.addEventListener(
        "submit",
        uploadCandlingImage
    );

    elements.dropzone?.addEventListener("dragover", event => {
        event.preventDefault();
        elements.dropzone.classList.add("drag-over");
    });

    elements.dropzone?.addEventListener("dragleave", () => {
        elements.dropzone.classList.remove("drag-over");
    });

    elements.dropzone?.addEventListener("drop", event => {
        event.preventDefault();
        elements.dropzone.classList.remove("drag-over");

        const file = event.dataTransfer?.files?.[0];

        if (!file || !elements.imageInput) return;

        const transfer = new DataTransfer();
        transfer.items.add(file);
        elements.imageInput.files = transfer.files;

        showImagePreview(file);
    });

    elements.sessionList?.addEventListener("click", event => {
        const button = event.target.closest(
            "[data-candling-session-id]"
        );

        if (!button) return;

        const sessionId = Number(
            button.dataset.candlingSessionId
        );

        if (!Number.isInteger(sessionId)) return;

        loadSession(sessionId);
    });

    elements.detectionList?.addEventListener("change", event => {
        const select = event.target.closest(
            "[data-candling-assignment]"
        );

        if (!select) return;

        const detectionId = Number(
            select.dataset.candlingAssignment
        );

        const eggId = Number(select.value);

        if (!Number.isInteger(detectionId)) return;

        if (!select.value) {
            state.pendingAssignments.delete(detectionId);
        } else if (Number.isInteger(eggId) && eggId > 0) {
            state.pendingAssignments.set(detectionId, eggId);
        }

        if (state.currentSession) {
            renderDetectionCards(state.currentSession.detections);
        }
    });

    elements.saveAssignmentsButton?.addEventListener(
        "click",
        saveAssignments
    );

    elements.reviewList?.addEventListener("submit", event => {
        const form = event.target.closest(
            "[data-candling-review-form]"
        );

        if (!form) return;

        event.preventDefault();
        submitManualReview(form);
    });

    // ------------------------------------------------------------
    // Initial load
    // ------------------------------------------------------------

    loadBatches();
});
