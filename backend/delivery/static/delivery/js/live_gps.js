(function () {
    const panel = document.getElementById("tc-driver-gps-panel");
    if (!panel) return;

    const toggleBtn = document.getElementById("tc-gps-toggle-btn");
    const stopBtn = document.getElementById("tc-gps-stop-btn");
    const standbyBtn = document.getElementById("tc-standby-gps-btn");
    const statusText = document.getElementById("tc-gps-status-text");
    const coordsText = document.getElementById("tc-gps-coords-text");

    const updateUrl = panel.dataset.updateUrl || "/delivery/api/location/update/";
    const stopUrl = panel.dataset.stopUrl || "/delivery/api/location/stop/";
    const standbyUrl = panel.dataset.standbyUrl || "/delivery/api/standby-location/";
    let canShare = panel.dataset.canShare === "true";
    let availabilityStatus = panel.dataset.availability || "available";

    let watchId = null;
    let lastSentAt = 0;
    let lastSuccessAt = 0;
    let staleTimer = null;
    let isSharing = false;
    const SEND_INTERVAL_MS = 15000;
    const STALE_THRESHOLD_MS = 180000;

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
            lastSuccessAt = Date.now();
            const first = (data.assignments || [])[0];
            let etaSummary = "Tracking Active";
            if (first && first.distance_km && first.eta_minutes) {
                etaSummary = `Tracking Active • Order #${first.order_id}: ~${first.distance_km} km (${first.eta_minutes} min ETA)`;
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
        if (staleTimer) {
            clearInterval(staleTimer);
            staleTimer = null;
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
            setStatus("Location Unavailable: Geolocation is not supported by this browser. Use Open Navigation instead.", "error");
            return;
        }
        setStatus("Requesting browser GPS permission...", "warn");
        if (staleTimer) clearInterval(staleTimer);
        staleTimer = setInterval(function () {
            if (isSharing && lastSuccessAt && (Date.now() - lastSuccessAt > STALE_THRESHOLD_MS)) {
                setStatus("GPS Stale: No recent location update (>3 min). Check signal or keep screen active.", "warn");
            }
        }, 30000);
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
                    setStatus("Permission Denied: Enable location access or use Open Navigation.", "error");
                    stopSharing();
                } else if (err.code === 3) {
                    setStatus("GPS Stale: GPS fix timed out due to weak signal. Retrying...", "warn");
                } else {
                    setStatus("Location Unavailable: Unable to acquire GPS fix. You can still complete deliveries normally.", "warn");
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
            try { sessionStorage.removeItem("tc_driver_gps_autostart"); } catch (e) {}
            stopSharing();
        });
    }

    async function sendStandbyCheckIn(silent) {
        if (availabilityStatus === "offline") {
            setStatus("You are Offline. Switch status to Available to check in your GPS for nearby orders.", "warn");
            return;
        }
        if (!navigator.geolocation) {
            if (!silent) setStatus("Geolocation is unavailable in this browser.", "error");
            return;
        }
        if (!silent) setStatus("Getting GPS fix for nearby order offers...", "warn");
        navigator.geolocation.getCurrentPosition(
            async function (pos) {
                try {
                    const resp = await fetch(standbyUrl, {
                        method: "POST",
                        headers: {
                            "Content-Type": "application/json",
                            "X-CSRFToken": getCookie("csrftoken") || "",
                        },
                        body: JSON.stringify({
                            latitude: pos.coords.latitude,
                            longitude: pos.coords.longitude,
                            accuracy: pos.coords.accuracy,
                        }),
                    });
                    const data = await resp.json();
                    if (!resp.ok || !data.success) {
                        if (!silent) setStatus(data.error || "Standby GPS check-in failed.", "error");
                        return;
                    }
                    setStatus("Standby Dispatch GPS active — you are visible for nearby auto-assigned orders.", "active");
                    if (coordsText) {
                        coordsText.textContent = `Standby check-in: ${pos.coords.latitude.toFixed(5)}, ${pos.coords.longitude.toFixed(5)} (±${Math.round(pos.coords.accuracy || 0)} m)`;
                    }
                    try { sessionStorage.setItem("tc_driver_standby_gps", "1"); } catch (e) {}
                } catch (err) {
                    if (!silent) setStatus("Network issue updating standby GPS.", "warn");
                }
            },
            function () {
                if (!silent) setStatus("Enable location permission so nearby store orders can reach you.", "warn");
            },
            { enableHighAccuracy: true, maximumAge: 15000, timeout: 10000 }
        );
    }

    if (standbyBtn) {
        standbyBtn.addEventListener("click", function () {
            sendStandbyCheckIn(false);
        });
    }

    const statusSwitcher = document.getElementById("tc-driver-status-switcher");
    if (statusSwitcher) {
        const availabilityUrl = statusSwitcher.dataset.availabilityUrl || "/delivery/api/availability/";
        const switchFeedback = document.getElementById("tc-status-switch-feedback");
        const headerPill = document.getElementById("tc-dp-header-status-pill");
        const bannerBadge = document.getElementById("tc-banner-status-badge");
        const statusButtons = Array.from(statusSwitcher.querySelectorAll(".tc-status-choice-btn"));

        function syncStatusBadges(statusVal) {
            statusButtons.forEach(function (btn) {
                const isSelected = btn.dataset.status === statusVal;
                btn.classList.toggle("active", isSelected);
                btn.setAttribute("aria-pressed", isSelected ? "true" : "false");
            });
            if (headerPill) {
                headerPill.className = "tc-dp-status-pill " + statusVal;
                headerPill.textContent =
                    statusVal === "available" ? "🟢 Online" :
                    statusVal === "busy" ? "🟡 Busy" : "⚪ Offline";
            }
            if (bannerBadge) {
                bannerBadge.textContent =
                    statusVal === "available" ? "🟢 Available for Orders" :
                    statusVal === "busy" ? "🟡 On Delivery / Busy" : "⚪ Offline";
            }
            availabilityStatus = statusVal;
            panel.dataset.availability = statusVal;
            if (standbyBtn) {
                standbyBtn.style.display = statusVal === "offline" ? "none" : "inline-flex";
            }
        }

        statusButtons.forEach(function (btn) {
            btn.addEventListener("click", async function () {
                const targetStatus = btn.dataset.status;
                if (!targetStatus || btn.disabled) return;
                statusButtons.forEach(function (b) { b.disabled = true; });
                if (switchFeedback) switchFeedback.textContent = "Saving...";
                try {
                    const resp = await fetch(availabilityUrl, {
                        method: "POST",
                        headers: {
                            "Content-Type": "application/json",
                            "X-CSRFToken": getCookie("csrftoken") || "",
                        },
                        body: JSON.stringify({ availability_status: targetStatus }),
                    });
                    const data = await resp.json();
                    if (!resp.ok || !data.success) {
                        if (switchFeedback) switchFeedback.textContent = data.error || "Could not update status.";
                        return;
                    }
                    syncStatusBadges(data.availability_status);
                    if (switchFeedback) switchFeedback.textContent = data.message || "Saved!";
                    if (data.availability_status === "offline") {
                        try { sessionStorage.removeItem("tc_driver_standby_gps"); } catch (e) {}
                        stopWatchOnly();
                        setStatus("You are Offline. Live and standby GPS paused.", "idle");
                    } else if (!canShare) {
                        setStatus("Click 'Check-In GPS for Nearby Orders' to receive auto-dispatched orders near store.", "idle");
                    }
                } catch (err) {
                    if (switchFeedback) switchFeedback.textContent = "Network error updating status.";
                } finally {
                    statusButtons.forEach(function (b) { b.disabled = false; });
                }
            });
        });
    }

    if (!canShare && availabilityStatus === "available") {
        let shouldAutoStandby = false;
        try { shouldAutoStandby = sessionStorage.getItem("tc_driver_standby_gps") === "1"; } catch (e) {}
        if (shouldAutoStandby) {
            sendStandbyCheckIn(true);
        }
    }

    document.querySelectorAll(".tc-start-delivery-form").forEach(function (frm) {
        frm.addEventListener("submit", function () {
            try { sessionStorage.setItem("tc_driver_gps_autostart", "1"); } catch (e) {}
        });
    });

    document.querySelectorAll(".tc-stop-gps-form").forEach(function (frm) {
        frm.addEventListener("submit", function () {
            try { sessionStorage.removeItem("tc_driver_gps_autostart"); } catch (e) {}
            stopWatchOnly();
        });
    });

    const logoutLink = document.getElementById("tc-driver-logout-link");
    if (logoutLink) {
        logoutLink.addEventListener("click", function () {
            try { sessionStorage.removeItem("tc_driver_gps_autostart"); } catch (e) {}
            stopSharing();
        });
    }

    const params = new URLSearchParams(window.location.search);
    const shouldAutoStart = params.get("gps_autostart") === "1" || (function () {
        try { return sessionStorage.getItem("tc_driver_gps_autostart") === "1"; } catch (e) { return false; }
    })();

    if (shouldAutoStart && canShare && !isSharing) {
        startSharing();
    }
})();
