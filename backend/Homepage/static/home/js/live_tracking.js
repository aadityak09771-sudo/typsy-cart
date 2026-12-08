(function () {
    const root = document.getElementById("tc-live-tracking-root");
    if (!root) return;

    const apiUrl = root.dataset.trackUrl;
    const isTerminalInitially = root.dataset.terminal === "true";
    const statusBanner = document.getElementById("tc-live-track-status");
    const updatedEl = document.getElementById("tc-live-track-updated");
    const etaBadge = document.getElementById("tc-live-track-eta");
    const driverInfoEl = document.getElementById("tc-live-track-driver");
    const mapContainer = document.getElementById("tc-live-track-map");
    const tileFallbackEl = document.getElementById("tc-live-track-tile-fallback");

    let mapInstance = null;
    let driverMarker = null;
    let destMarker = null;
    let pollTimer = null;
    let hasFittedBounds = false;

    function ensureMap(centerLat, centerLng) {
        if (!mapContainer || typeof L === "undefined") return null;
        if (!mapInstance) {
            mapContainer.style.display = "block";
            mapInstance = L.map(mapContainer).setView([centerLat, centerLng], 13);
            const tileUrl = window.TIPSYCART_MAP_TILE_URL || "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
            const tileAttr = window.TIPSYCART_MAP_ATTRIBUTION || "&copy; OpenStreetMap contributors";
            const tileLayer = L.tileLayer(tileUrl, {
                maxZoom: 19,
                attribution: tileAttr,
            });
            tileLayer.on("tileerror", function () {
                if (tileFallbackEl) tileFallbackEl.style.display = "block";
            });
            tileLayer.addTo(mapInstance);
        }
        return mapInstance;
    }

    function renderPayload(data) {
        if (!data || !data.success) return;

        if (statusBanner) {
            statusBanner.textContent = data.status_message || "Tracking status updated.";
            statusBanner.style.color = data.is_stale ? "#b45309" : (data.tracking_active ? "#047857" : "#475569");
        }

        if (etaBadge) {
            if (data.tracking_active && data.distance_km && data.eta_minutes) {
                etaBadge.textContent = `📍 ~${data.distance_km} km away • Est. arrival ${data.eta_minutes} min`;
                etaBadge.style.display = "inline-block";
            } else {
                etaBadge.style.display = "none";
            }
        }

        if (driverInfoEl && data.driver) {
            const plate = data.driver.vehicle_number ? ` (${data.driver.vehicle_number})` : "";
            driverInfoEl.textContent = `Delivery Partner: ${data.driver.name} — ${data.driver.vehicle_type}${plate}`;
            driverInfoEl.style.display = "block";
        } else if (driverInfoEl) {
            driverInfoEl.style.display = "none";
        }

        const hasDriverCoords = data.tracking_active && data.driver_location;
        const hasDestCoords = Boolean(data.destination);

        if ((hasDriverCoords || hasDestCoords) && typeof L !== "undefined") {
            const focusLat = hasDriverCoords ? data.driver_location.latitude : data.destination.latitude;
            const focusLng = hasDriverCoords ? data.driver_location.longitude : data.destination.longitude;
            const map = ensureMap(focusLat, focusLng);
            if (map) {
                const bounds = [];
                if (hasDestCoords) {
                    const dPos = [data.destination.latitude, data.destination.longitude];
                    bounds.push(dPos);
                    if (!destMarker) {
                        destMarker = L.marker(dPos).addTo(map).bindPopup("Delivery Destination");
                    } else {
                        destMarker.setLatLng(dPos);
                    }
                }
                if (hasDriverCoords) {
                    const rPos = [data.driver_location.latitude, data.driver_location.longitude];
                    bounds.push(rPos);
                    if (!driverMarker) {
                        driverMarker = L.marker(rPos).addTo(map).bindPopup("Delivery Partner");
                    } else {
                        driverMarker.setLatLng(rPos);
                    }
                }
                if (!hasFittedBounds) {
                    if (bounds.length === 2) {
                        map.fitBounds(bounds, { padding: [36, 36] });
                        hasFittedBounds = true;
                    } else if (bounds.length === 1) {
                        map.setView(bounds[0], 14);
                        hasFittedBounds = true;
                    }
                }
            }
        }

        if (updatedEl) {
            if (data.tracking_active && data.driver_location && data.driver_location.updated_at) {
                const dt = new Date(data.driver_location.updated_at);
                const ageSec = data.driver_location.age_seconds;
                const ageLabel = ageSec < 60 ? `${ageSec}s ago` : `${Math.round(ageSec / 60)}m ago`;
                updatedEl.textContent = `Last location update: ${dt.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })} (${ageLabel})${data.is_stale ? " — Signal stale" : ""}`;
                updatedEl.style.color = data.is_stale ? "#b45309" : "#0f766e";
                updatedEl.style.display = "block";
            } else {
                updatedEl.style.display = "none";
            }
        }

        if (data.is_terminal) {
            if (mapContainer) mapContainer.style.display = "none";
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
