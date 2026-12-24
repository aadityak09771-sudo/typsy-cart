(function () {
    const root = document.getElementById("tc-live-tracking-root");
    if (!root) return;

    const apiUrl = root.dataset.trackUrl;
    const isTerminalInitially = root.dataset.terminal === "true";
    const statusBanner = document.getElementById("tc-live-track-status");
    const updatedEl = document.getElementById("tc-live-track-updated");
    const etaBadge = document.getElementById("tc-live-track-eta");
    const driverInfoEl = document.getElementById("tc-live-track-driver");
    const coordsPanel = document.getElementById("tc-live-track-coords-panel");
    const coordsTextEl = document.getElementById("tc-live-track-coords-text");
    const gmapsLinkEl = document.getElementById("tc-live-track-gmaps-link");

    let pollTimer = null;

    function renderPayload(data) {
        if (!data || !data.success) return;

        if (statusBanner) {
            statusBanner.textContent = data.status_message || "Tracking status updated.";
            statusBanner.style.color = data.is_stale ? "#B45309" : (data.tracking_active ? "#047857" : "#475569");
        }

        if (etaBadge) {
            if (data.tracking_active && data.distance_km && data.eta_minutes) {
                etaBadge.textContent = `~${data.distance_km} km away • Est. arrival ${data.eta_minutes} min`;
                etaBadge.style.display = "inline-block";
            } else {
                etaBadge.style.display = "none";
            }
        }

        if (driverInfoEl) {
            driverInfoEl.textContent = "";
            if (data.driver) {
                const plate = data.driver.vehicle_number ? ` (${data.driver.vehicle_number})` : "";
                driverInfoEl.style.display = "flex";
                driverInfoEl.style.flexWrap = "wrap";
                driverInfoEl.style.alignItems = "center";
                driverInfoEl.style.justifyContent = "space-between";
                driverInfoEl.style.gap = "10px";

                const infoSpan = document.createElement("span");
                infoSpan.textContent = `Delivery Partner: ${data.driver.name} — ${data.driver.vehicle_type}${plate}`;
                driverInfoEl.appendChild(infoSpan);

                if (data.driver.phone && !data.is_terminal) {
                    const callBtn = document.createElement("a");
                    callBtn.href = `tel:${data.driver.phone}`;
                    callBtn.textContent = `📞 Call Rider (${data.driver.phone})`;
                    callBtn.style.cssText = "display:inline-flex;align-items:center;gap:6px;background:#F97316;color:#ffffff;padding:7px 14px;border-radius:999px;font-size:12.5px;font-weight:700;text-decoration:none;white-space:nowrap;";
                    driverInfoEl.appendChild(callBtn);
                }
            } else if (!data.is_terminal) {
                driverInfoEl.style.display = "block";
                driverInfoEl.style.color = "#64748B";
                driverInfoEl.textContent = "Delivery Partner will be assigned once your order is packed.";
            } else {
                driverInfoEl.style.display = "none";
            }
        }

        const hasDriverCoords = Boolean(data.tracking_active && data.driver_location && data.driver_location.latitude != null);
        const hasDestCoords = Boolean(data.destination && data.destination.latitude != null);
        const mapsUrl = data.google_maps_directions_url || data.google_maps_search_url || "";

        if (coordsPanel && (hasDriverCoords || hasDestCoords || mapsUrl)) {
            coordsPanel.style.display = "block";
            if (coordsTextEl) {
                const lines = [];
                if (data.store && data.store.name) {
                    lines.push(`Store: ${data.store.name} (${data.store.address || "Geeta Nagar, Kanpur"})`);
                }
                if (hasDriverCoords) {
                    lines.push(`Rider GPS: ${data.driver_location.latitude}, ${data.driver_location.longitude}`);
                }
                if (hasDestCoords) {
                    lines.push(`Destination GPS: ${data.destination.latitude}, ${data.destination.longitude}`);
                }
                coordsTextEl.textContent = lines.join(" • ");
            }
            if (gmapsLinkEl) {
                if (mapsUrl && !data.is_terminal) {
                    gmapsLinkEl.href = mapsUrl;
                    gmapsLinkEl.style.display = "inline-flex";
                } else {
                    gmapsLinkEl.style.display = "none";
                }
            }
        } else if (coordsPanel) {
            coordsPanel.style.display = "none";
        }

        if (updatedEl) {
            if (hasDriverCoords && data.driver_location.updated_at) {
                const dt = new Date(data.driver_location.updated_at);
                const ageSec = data.driver_location.age_seconds;
                const ageLabel = ageSec < 60 ? `${ageSec}s ago` : `${Math.round(ageSec / 60)}m ago`;
                updatedEl.textContent = `Last GPS update: ${dt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })} (${ageLabel})${data.is_stale ? " — Signal stale" : ""}`;
                updatedEl.style.color = data.is_stale ? "#B45309" : "#0F766E";
                updatedEl.style.display = "block";
            } else {
                updatedEl.style.display = "none";
            }
        }

        if (data.is_terminal) {
            if (etaBadge) etaBadge.style.display = "none";
            if (pollTimer) {
                clearInterval(pollTimer);
                pollTimer = null;
            }
        }
    }

    async function fetchUpdate() {
        if (!apiUrl) return;
        try {
            const resp = await fetch(apiUrl, { credentials: "same-origin" });
            if (resp.status === 401 || resp.status === 403) {
                if (pollTimer) {
                    clearInterval(pollTimer);
                    pollTimer = null;
                }
                return;
            }
            const data = await resp.json();
            renderPayload(data);
        } catch (err) {
            if (statusBanner) {
                statusBanner.textContent = "Unable to refresh live location due to network error.";
            }
        }
    }

    const initialScript = document.getElementById("tc-live-tracking-initial");
    if (initialScript) {
        try {
            renderPayload(JSON.parse(initialScript.textContent));
        } catch (e) {}
    }

    if (!isTerminalInitially && apiUrl) {
        pollTimer = setInterval(fetchUpdate, 15000);
    }
})();
