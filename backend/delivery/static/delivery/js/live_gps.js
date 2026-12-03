(function () {
    const panel = document.getElementById("tc-driver-gps-panel");
    if (!panel) return;

    const toggleBtn = document.getElementById("tc-gps-toggle-btn");
    const stopBtn = document.getElementById("tc-gps-stop-btn");
    const statusText = document.getElementById("tc-gps-status-text");
    const coordsText = document.getElementById("tc-gps-coords-text");

    const updateUrl = panel.dataset.updateUrl || "/delivery/api/location/update/";
    const stopUrl = panel.dataset.stopUrl || "/delivery/api/location/stop/";
    const canShare = panel.dataset.canShare === "true";

    let watchId = null;
    let lastSentAt = 0;
    let isSharing = false;
    const SEND_INTERVAL_MS = 15000;

    function getCookie(name) {
        let val = null;
        if (document.cookie && document.cookie !== "") {
            for (const c of document.cookie.split(";")) {
                const trimmed = c.trim();
                if (trimmed.startsWith(name + "=")) {
                    val = decodeURIComponent(trimmed.slice(name.length + 1));
                    break;
                }
            }
        }
        return val;
    }

    function setStatus(message, tone) {
        if (!statusText) return;
        statusText.textContent = message;
        statusText.style.color =
            tone === "error" ? "#b91c1c" :
            tone === "active" ? "#047857" :
            tone === "warn" ? "#b45309" : "#475569";
    }

    async function sendCoordinates(latitude, longitude, accuracy) {
        try {
            const resp = await fetch(updateUrl, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": getCookie("csrftoken") || "",
                },
                body: JSON.stringify({ latitude, longitude, accuracy }),
            });
            const data = await resp.json();
            if (!resp.ok || !data.success) {
                setStatus(data.error || "Unable to share location.", "error");
                if (resp.status === 403) {
                    stopWatchOnly();
                }
                return;
            }
            const first = (data.assignments || [])[0];
            let etaSummary = "Live GPS active";
            if (first && first.distance_km && first.eta_minutes) {
                etaSummary = `Live GPS active • Order #${first.order_id}: ~${first.distance_km} km (${first.eta_minutes} min ETA)`;
            }
            setStatus(etaSummary, "active");
            if (coordsText) {
                coordsText.textContent = `Current fix: ${latitude.toFixed(5)}, ${longitude.toFixed(5)} (±${Math.round(accuracy || 0)} m)`;
            }
        } catch (err) {
            setStatus("Network issue sending GPS update. Retrying automatically on next fix...", "warn");
        }
    }

    function stopWatchOnly() {
        if (watchId !== null && navigator.geolocation) {
            navigator.geolocation.clearWatch(watchId);
            watchId = null;
        }
        isSharing = false;
        if (toggleBtn) toggleBtn.classList.remove("hidden");
        if (stopBtn) stopBtn.classList.add("hidden");
    }

    async function stopSharing() {
        stopWatchOnly();
        setStatus("Live GPS sharing stopped.", "idle");
        if (coordsText) coordsText.textContent = "";
        try {
            await fetch(stopUrl, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": getCookie("csrftoken") || "",
                },
                body: "{}",
            });
        } catch (err) {
            // Safe best-effort stop
        }
    }

    function startSharing() {
        if (!canShare) {
            setStatus("GPS sharing requires an active assigned delivery and non-offline status.", "warn");
            return;
        }
        if (!navigator.geolocation) {
            setStatus("Geolocation is not supported by this browser. You can still use OpenStreetMap directions.", "error");
            return;
        }
        setStatus("Requesting browser GPS permission...", "warn");
        watchId = navigator.geolocation.watchPosition(
            function (pos) {
                isSharing = true;
                if (toggleBtn) toggleBtn.classList.add("hidden");
                if (stopBtn) stopBtn.classList.remove("hidden");

                const now = Date.now();
                if (now - lastSentAt >= SEND_INTERVAL_MS || lastSentAt === 0) {
                    lastSentAt = now;
                    sendCoordinates(pos.coords.latitude, pos.coords.longitude, pos.coords.accuracy);
                }
            },
            function (err) {
                if (err.code === 1) {
                    setStatus("GPS permission denied. Please enable location access or use manual map directions.", "error");
                    stopSharing();
                } else if (err.code === 3) {
                    setStatus("GPS fix timed out due to weak signal. Retrying...", "warn");
                } else {
                    setStatus("Location temporarily unavailable. You can still complete deliveries normally.", "warn");
                }
            },
            {
                enableHighAccuracy: true,
                maximumAge: 10000,
                timeout: 12000,
            }
        );
    }

    if (toggleBtn) {
        toggleBtn.addEventListener("click", function () {
            if (!isSharing) startSharing();
        });
    }
    if (stopBtn) {
        stopBtn.addEventListener("click", function () {
            stopSharing();
        });
    }
})();
