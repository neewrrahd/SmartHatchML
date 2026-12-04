
/* ==========================================
   SMARTHATCHML - DASHBOARD JAVASCRIPT
========================================== */

document.addEventListener("DOMContentLoaded", () => {

    const systemStatus = document.getElementById(
        "system-status"
    );

    const statusIndicator = document.querySelector(
        ".status-indicator"
    );

    const environmentStatus = document.getElementById(
        "environment-status"
    );

    const candlingStatus = document.getElementById(
        "candling-status"
    );


    // ======================================
    // UPDATE BACKEND STATUS
    // ======================================

    function updateBackendStatus(online) {

        if (systemStatus) {

            systemStatus.textContent = online
                ? "Backend Online"
                : "Backend Offline";

        }

        if (statusIndicator) {

            statusIndicator.style.background = online
                ? "#24865d"
                : "#c34e4e";

        }

    }


    // ======================================
    // UPDATE HARDWARE STATUS
    // ======================================

    function updateHardwareStatus(hardware) {

        if (!hardware) {
            return;
        }

        if (environmentStatus) {

            environmentStatus.textContent =
                hardware.sht45 === "connected"
                    ? "Connected"
                    : "Not Connected";

        }

        if (candlingStatus) {

            candlingStatus.textContent =
                hardware.candling_leds === "installed"
                    ? "Installed"
                    : "Not Installed";

        }

    }


    // ======================================
    // SYSTEM HEALTH CHECK
    // ======================================

    async function checkSystemHealth() {

        try {

            const response = await fetch(
                "/api/health",
                {
                    method: "GET",
                    headers: {
                        "Accept": "application/json"
                    },
                    cache: "no-store"
                }
            );

            if (!response.ok) {

                throw new Error(
                    `Health check failed: ${response.status}`
                );

            }

            const data = await response.json();

            updateBackendStatus(
                data.status === "ok"
            );

            updateHardwareStatus(
                data.hardware
            );

            console.log(
                "SmartHatchML Health:",
                data
            );

        }

        catch (error) {

            updateBackendStatus(false);

            console.error(
                "SmartHatchML connection error:",
                error
            );

        }

    }


    // ======================================
    // INITIALIZE DASHBOARD
    // ======================================

    checkSystemHealth();


    // Refresh system status every 30 seconds
    setInterval(
        checkSystemHealth,
        30000
    );

});
