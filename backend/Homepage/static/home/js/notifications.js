(function () {
    "use strict";

    var cfg = window.TIPSYCART_NOTIF_CONFIG || {};
    var roleKey = cfg.role || "guest";
    var POLL_INTERVAL_MS = 7000;
    var STORAGE_MUTE_KEY = "tc_notif_muted";
    var STORAGE_VOL_KEY = "tc_notif_volume";
    var STORAGE_SEEN_SOUND_KEY = "tc_notif_sound_seen_" + roleKey;

    var latestId = 0;
    var initialized = false;
    var activeFilter = "all";
    var pollTimer = null;
    var cachedItems = [];
    var audioCtx = null;
    var audioUnlocked = false;
    var lastSoundAt = 0;

    function getCookie(name) {
        var value = "; " + document.cookie;
        var parts = value.split("; " + name + "=");
        if (parts.length === 2) {
            return parts.pop().split(";").shift();
        }
        return "";
    }

    function getCsrfToken() {
        return cfg.csrfToken || getCookie("csrftoken") || "";
    }

    function escapeHtml(str) {
        return String(str || "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    function isMuted() {
        return localStorage.getItem(STORAGE_MUTE_KEY) === "1";
    }

    function setMuted(val) {
        localStorage.setItem(STORAGE_MUTE_KEY, val ? "1" : "0");
    }

    function getVolume() {
        var raw = parseFloat(localStorage.getItem(STORAGE_VOL_KEY) || "0.22");
        if (isNaN(raw) || raw < 0.05 || raw > 0.6) {
            return 0.22;
        }
        return raw;
    }

    function setVolume(val) {
        localStorage.setItem(STORAGE_VOL_KEY, String(val));
    }

    function getSeenSoundIds() {
        try {
            var arr = JSON.parse(sessionStorage.getItem(STORAGE_SEEN_SOUND_KEY) || "[]");
            return Array.isArray(arr) ? arr : [];
        } catch (e) {
            return [];
        }
    }

    function markSoundSeen(id) {
        if (!id) {
            return;
        }
        try {
            var arr = getSeenSoundIds();
            if (arr.indexOf(id) === -1) {
                arr.push(id);
                if (arr.length > 100) {
                    arr = arr.slice(-100);
                }
                sessionStorage.setItem(STORAGE_SEEN_SOUND_KEY, JSON.stringify(arr));
            }
        } catch (e) {
            /* ignore storage quota */
        }
    }

    function unlockAudio() {
        var Ctx = window.AudioContext || window.webkitAudioContext;
        if (!Ctx) {
            return Promise.resolve(false);
        }
        if (!audioCtx) {
            try {
                audioCtx = new Ctx();
            } catch (e) {
                return Promise.resolve(false);
            }
        }
        if (audioCtx.state === "suspended") {
            return audioCtx.resume().then(function () {
                audioUnlocked = audioCtx.state === "running";
                updateSoundHint();
                return audioUnlocked;
            }).catch(function () {
                audioUnlocked = false;
                updateSoundHint();
                return false;
            });
        }
        audioUnlocked = audioCtx.state === "running";
        updateSoundHint();
        return Promise.resolve(audioUnlocked);
    }

    function getTonePattern(soundType) {
        switch (soundType) {
            case "cart_add":
                return [[1318.5, 0.0, 0.11]];
            case "order_success":
                return [[523.25, 0.0, 0.12], [659.25, 0.11, 0.12], [783.99, 0.22, 0.20]];
            case "new_order":
                return [[880.0, 0.0, 0.13], [1108.73, 0.12, 0.18]];
            case "staff_packing_new_order":
            case "staff_new_order":
                return [[783.99, 0.0, 0.13], [987.77, 0.12, 0.18]];
            case "delivery_offer":
            case "assignment_new":
                return [[698.46, 0.0, 0.11], [880.0, 0.10, 0.11], [1046.5, 0.20, 0.18]];
            default:
                return [[1046.5, 0.0, 0.13], [1318.5, 0.12, 0.18]];
        }
    }

    function playSound(soundType, dedupKey) {
        if (isMuted()) {
            return false;
        }
        if (dedupKey && getSeenSoundIds().indexOf(dedupKey) !== -1) {
            return false;
        }
        var nowMs = Date.now();
        if (nowMs - lastSoundAt < 180) {
            return false;
        }
        var Ctx = window.AudioContext || window.webkitAudioContext;
        if (!Ctx) {
            return false;
        }
        if (!audioCtx) {
            try {
                audioCtx = new Ctx();
            } catch (e) {
                return false;
            }
        }
        if (audioCtx.state !== "running") {
            updateSoundHint();
            return false;
        }

        var vol = getVolume();
        var now = audioCtx.currentTime;
        var pattern = getTonePattern(soundType);

        pattern.forEach(function (step) {
            var osc = audioCtx.createOscillator();
            var gain = audioCtx.createGain();
            osc.type = "sine";
            osc.frequency.setValueAtTime(step[0], now + step[1]);
            gain.gain.setValueAtTime(0.0001, now + step[1]);
            gain.gain.exponentialRampToValueAtTime(vol, now + step[1] + 0.015);
            gain.gain.exponentialRampToValueAtTime(0.0001, now + step[1] + step[2]);
            osc.connect(gain);
            gain.connect(audioCtx.destination);
            osc.start(now + step[1]);
            osc.stop(now + step[1] + step[2] + 0.02);
        });

        lastSoundAt = nowMs;
        if (dedupKey) {
            markSoundSeen(dedupKey);
        }
        return true;
    }

    function bindUnlockListeners() {
        ["pointerdown", "touchstart", "keydown"].forEach(function (ev) {
            document.addEventListener(ev, function () { unlockAudio(); }, { passive: true });
        });
    }

    window.TipsyCartSound = {
        play: function (soundType, dedupKey) {
            if (isMuted()) {
                return false;
            }
            if (!audioUnlocked) {
                unlockAudio().then(function (ok) {
                    if (ok) {
                        playSound(soundType, dedupKey);
                    }
                });
                return false;
            }
            return playSound(soundType, dedupKey);
        },
        unlock: unlockAudio,
        isMuted: isMuted,
        setMuted: setMuted,
        getVolume: getVolume,
        setVolume: setVolume,
        isUnlocked: function () { return audioUnlocked; }
    };

    bindUnlockListeners();

    if (!cfg.role || !cfg.isAuthenticated) {
        return;
    }

    function getUiElements() {
        return {
            bellBtn: document.getElementById("tc-notif-bell-btn"),
            badge: document.getElementById("tc-notif-badge"),
            panel: document.getElementById("tc-notif-panel"),
            list: document.getElementById("tc-notif-list"),
            muteBtn: document.getElementById("tc-notif-mute-btn"),
            markAllBtn: document.getElementById("tc-notif-mark-all-btn"),
            volSelect: document.getElementById("tc-notif-vol-select"),
            soundHint: document.getElementById("tc-notif-sound-hint"),
            toastStack: document.getElementById("tc-notif-toast-stack")
        };
    }

    function ensureToastStack() {
        var stack = document.getElementById("tc-notif-toast-stack");
        if (!stack) {
            stack = document.createElement("div");
            stack.id = "tc-notif-toast-stack";
            stack.className = "tc-notif-toast-stack";
            stack.setAttribute("aria-live", "polite");
            document.body.appendChild(stack);
        }
        return stack;
    }

    function updateSoundHint() {
        var els = getUiElements();
        if (!els.soundHint) {
            return;
        }
        if (isMuted()) {
            els.soundHint.textContent = "Sound alerts muted";
        } else if (!audioUnlocked) {
            els.soundHint.innerHTML =
                '<span>Audio paused by browser</span> ' +
                '<button type="button" id="tc-enable-sound-btn" class="tc-notif-enable-sound-btn">Enable notification sound</button>';
            var enableBtn = document.getElementById("tc-enable-sound-btn");
            if (enableBtn) {
                enableBtn.addEventListener("click", function (e) {
                    e.stopPropagation();
                    unlockAudio().then(function (ok) {
                        if (ok) {
                            playSound("default", 0);
                        }
                    });
                });
            }
        } else {
            els.soundHint.textContent = "Sound chime active";
        }
    }

    function updateMuteUi() {
        var els = getUiElements();
        if (els.muteBtn) {
            els.muteBtn.textContent = isMuted() ? "🔇 Unmute" : "🔊 Mute";
        }
        if (els.volSelect) {
            els.volSelect.value = String(getVolume());
        }
        updateSoundHint();
    }

    function updateBadge(count) {
        var els = getUiElements();
        if (!els.badge || !els.bellBtn) {
            return;
        }
        els.badge.textContent = count > 99 ? "99+" : String(count);
        if (count > 0) {
            els.badge.classList.remove("is-zero");
            els.bellBtn.classList.add("has-unread");
        } else {
            els.badge.classList.add("is-zero");
            els.bellBtn.classList.remove("has-unread");
        }
    }

    function markNotificationRead(notifId) {
        return fetch("/api/notifications/" + notifId + "/read/", {
            method: "POST",
            credentials: "same-origin",
            headers: {
                "X-CSRFToken": getCsrfToken(),
                "Content-Type": "application/json"
            }
        })
            .then(function (r) { return r.json(); })
            .then(function (data) {
                if (data && data.ok) {
                    updateBadge(data.unread_count || 0);
                    cachedItems = cachedItems.map(function (item) {
                        if (item.id === notifId) {
                            item.is_read = true;
                        }
                        return item;
                    });
                    renderList();
                }
                return data;
            })
            .catch(function () { /* ignore */ });
    }

    function submitDriverAction(assignmentId, action, reason, containerEl) {
        var buttons = containerEl ? containerEl.querySelectorAll("button") : [];
        buttons.forEach(function (b) { b.disabled = true; });

        return fetch("/api/notifications/driver-action/" + assignmentId + "/", {
            method: "POST",
            credentials: "same-origin",
            headers: {
                "X-CSRFToken": getCsrfToken(),
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                action: action,
                rejection_reason: reason || ""
            })
        })
            .then(function (r) { return r.json().then(function (d) { return { status: r.status, data: d }; }); })
            .then(function (res) {
                if (res.data && res.data.ok) {
                    if (res.data.redirect_url) {
                        window.location.href = res.data.redirect_url;
                    }
                } else {
                    buttons.forEach(function (b) { b.disabled = false; });
                    alert((res.data && res.data.error) || "Could not complete action.");
                }
            })
            .catch(function () {
                buttons.forEach(function (b) { b.disabled = false; });
                alert("Network error while updating assignment.");
            });
    }

    function renderDriverActionButtons(item) {
        var meta = item.metadata || {};
        if (cfg.role !== "driver" || item.event_type !== "assignment_new" || !meta.can_accept_reject || !meta.assignment_id) {
            return "";
        }
        return (
            '<button type="button" class="tc-notif-btn tc-notif-btn-accept" data-driver-accept="' +
            meta.assignment_id + '">Accept Order</button>' +
            '<button type="button" class="tc-notif-btn tc-notif-btn-reject" data-driver-reject-toggle="' +
            meta.assignment_id + '">Reject Order</button>' +
            '<div class="tc-notif-reject-box" data-reject-box="' + meta.assignment_id + '">' +
            '<input type="text" class="tc-notif-reject-input" placeholder="Enter rejection reason..." maxlength="200">' +
            '<button type="button" class="tc-notif-btn tc-notif-btn-reject" data-driver-reject-submit="' +
            meta.assignment_id + '">Confirm Reject</button>' +
            "</div>"
        );
    }

    function renderList() {
        var els = getUiElements();
        if (!els.list) {
            return;
        }
        var items = cachedItems.filter(function (item) {
            return activeFilter === "unread" ? !item.is_read : true;
        });

        if (!items.length) {
            els.list.innerHTML = '<div class="tc-notif-empty">' +
                (activeFilter === "unread" ? "No unread notifications." : "No notifications yet.") +
                "</div>";
            return;
        }

        els.list.innerHTML = items.map(function (item) {
            var openBtn = item.action_url
                ? '<a href="' + escapeHtml(item.action_url) + '" class="tc-notif-btn tc-notif-btn-primary" data-notif-open="' + item.id + '">Open</a>'
                : "";
            var readBtn = !item.is_read
                ? '<button type="button" class="tc-notif-btn tc-notif-btn-ghost" data-notif-read="' + item.id + '">Mark read</button>'
                : "";
            return (
                '<div class="tc-notif-item ' + (item.is_read ? "" : "is-unread") + '" data-notif-id="' + item.id + '">' +
                '<div class="tc-notif-item-top">' +
                '<div class="tc-notif-item-title">' + escapeHtml(item.title) + "</div>" +
                '<div class="tc-notif-item-time">' + escapeHtml(item.created_at_display) + "</div>" +
                "</div>" +
                '<div class="tc-notif-item-msg">' + escapeHtml(item.message) + "</div>" +
                '<div class="tc-notif-item-actions">' +
                openBtn +
                renderDriverActionButtons(item) +
                readBtn +
                "</div>" +
                "</div>"
            );
        }).join("");
    }

    function showToast(item) {
        var stack = ensureToastStack();
        var toast = document.createElement("div");
        toast.className = "tc-notif-toast";
        var openHtml = item.action_url
            ? '<a href="' + escapeHtml(item.action_url) + '" class="tc-notif-btn tc-notif-btn-orange" data-notif-open="' + item.id + '">View</a>'
            : "";
        toast.innerHTML =
            '<div class="tc-notif-toast-head">' +
            '<div class="tc-notif-toast-title">' + escapeHtml(item.title) + "</div>" +
            '<button type="button" class="tc-notif-toast-close" aria-label="Dismiss">&times;</button>' +
            "</div>" +
            '<div class="tc-notif-toast-msg">' + escapeHtml(item.message) + "</div>" +
            '<div class="tc-notif-item-actions">' +
            openHtml +
            renderDriverActionButtons(item) +
            "</div>";

        toast.querySelector(".tc-notif-toast-close").addEventListener("click", function () {
            toast.remove();
        });
        bindActionContainer(toast);
        stack.prepend(toast);

        while (stack.children.length > 3) {
            stack.lastElementChild.remove();
        }
        setTimeout(function () {
            if (toast.parentNode) {
                toast.remove();
            }
        }, 12000);
    }

    function bindActionContainer(container) {
        if (!container || container.dataset.tcBound === "1") {
            return;
        }
        container.dataset.tcBound = "1";
        container.addEventListener("click", function (e) {
            var readBtn = e.target.closest("[data-notif-read]");
            if (readBtn) {
                e.stopPropagation();
                markNotificationRead(parseInt(readBtn.getAttribute("data-notif-read"), 10));
                return;
            }
            var openLink = e.target.closest("[data-notif-open]");
            if (openLink) {
                var nid = parseInt(openLink.getAttribute("data-notif-open"), 10);
                markNotificationRead(nid);
                return;
            }
            var acceptBtn = e.target.closest("[data-driver-accept]");
            if (acceptBtn) {
                e.stopPropagation();
                submitDriverAction(acceptBtn.getAttribute("data-driver-accept"), "accept", "", acceptBtn.closest(".tc-notif-item, .tc-notif-toast"));
                return;
            }
            var rejectToggle = e.target.closest("[data-driver-reject-toggle]");
            if (rejectToggle) {
                e.stopPropagation();
                var aid = rejectToggle.getAttribute("data-driver-reject-toggle");
                var scope = rejectToggle.closest(".tc-notif-item, .tc-notif-toast");
                var box = scope ? scope.querySelector('[data-reject-box="' + aid + '"]') : null;
                if (box) {
                    box.classList.toggle("is-open");
                }
                return;
            }
            var rejectSubmit = e.target.closest("[data-driver-reject-submit]");
            if (rejectSubmit) {
                e.stopPropagation();
                var asgnId = rejectSubmit.getAttribute("data-driver-reject-submit");
                var parent = rejectSubmit.closest(".tc-notif-item, .tc-notif-toast");
                var input = parent ? parent.querySelector('[data-reject-box="' + asgnId + '"] .tc-notif-reject-input') : null;
                var reason = input ? input.value.trim() : "";
                if (!reason) {
                    alert("Please enter a rejection reason.");
                    return;
                }
                submitDriverAction(asgnId, "reject", reason, parent);
            }
        });
    }

    function fetchNotifications(isInitial) {
        var url = "/api/notifications/?role=" + encodeURIComponent(cfg.role);
        if (!isInitial && latestId > 0) {
            url += "&since_id=" + latestId;
        }
        fetch(url, { credentials: "same-origin" })
            .then(function (r) {
                if (!r.ok) {
                    return null;
                }
                return r.json();
            })
            .then(function (data) {
                if (!data || !data.ok) {
                    return;
                }
                updateBadge(data.unread_count || 0);
                var incoming = Array.isArray(data.notifications) ? data.notifications : [];
                if (isInitial) {
                    cachedItems = incoming;
                    latestId = data.latest_id || 0;
                    initialized = true;
                    renderList();
                    return;
                }
                if (incoming.length > 0) {
                    var existingIds = {};
                    cachedItems.forEach(function (i) { existingIds[i.id] = true; });
                    var brandNew = incoming.filter(function (i) { return !existingIds[i.id]; });
                    cachedItems = brandNew.concat(cachedItems).slice(0, 40);
                    if (data.latest_id && data.latest_id > latestId) {
                        latestId = data.latest_id;
                    }
                    renderList();
                    if (brandNew.length > 0) {
                        playSound(brandNew[0].event_type, brandNew[0].id);
                        brandNew.slice(0, 2).reverse().forEach(showToast);
                    }
                }
            })
            .catch(function () { /* silent polling resilience */ });
    }

    function startPolling() {
        if (pollTimer) {
            clearInterval(pollTimer);
        }
        pollTimer = setInterval(function () {
            if (!document.hidden && initialized) {
                fetchNotifications(false);
            }
        }, POLL_INTERVAL_MS);
    }

    document.addEventListener("visibilitychange", function () {
        if (!document.hidden && initialized) {
            fetchNotifications(false);
        }
    });

    document.addEventListener("DOMContentLoaded", function () {
        updateMuteUi();

        var els = getUiElements();
        bindActionContainer(els.list);

        if (els.bellBtn && els.panel) {
            els.bellBtn.addEventListener("click", function (e) {
                e.stopPropagation();
                unlockAudio();
                els.panel.classList.toggle("is-open");
            });
            document.addEventListener("click", function (e) {
                if (!els.panel.contains(e.target) && !els.bellBtn.contains(e.target)) {
                    els.panel.classList.remove("is-open");
                }
            });
        }

        document.querySelectorAll(".tc-notif-tab").forEach(function (tab) {
            tab.addEventListener("click", function () {
                document.querySelectorAll(".tc-notif-tab").forEach(function (t) {
                    t.classList.remove("is-active");
                });
                tab.classList.add("is-active");
                activeFilter = tab.getAttribute("data-filter") || "all";
                renderList();
            });
        });

        if (els.muteBtn) {
            els.muteBtn.addEventListener("click", function () {
                unlockAudio().then(function (ok) {
                    var nextMuted = !isMuted();
                    setMuted(nextMuted);
                    updateMuteUi();
                    if (!nextMuted && ok) {
                        playSound("default", 0);
                    }
                });
            });
        }

        if (els.volSelect) {
            els.volSelect.addEventListener("change", function () {
                unlockAudio().then(function (ok) {
                    setVolume(els.volSelect.value);
                    if (!isMuted() && ok) {
                        playSound("default", 0);
                    }
                });
            });
        }

        if (els.markAllBtn) {
            els.markAllBtn.addEventListener("click", function () {
                fetch("/api/notifications/read-all/", {
                    method: "POST",
                    credentials: "same-origin",
                    headers: {
                        "X-CSRFToken": getCsrfToken(),
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify({ role: cfg.role })
                })
                    .then(function (r) { return r.json(); })
                    .then(function (data) {
                        if (data && data.ok) {
                            updateBadge(0);
                            cachedItems = cachedItems.map(function (i) {
                                i.is_read = true;
                                return i;
                            });
                            renderList();
                        }
                    })
                    .catch(function () { /* ignore */ });
            });
        }

        fetchNotifications(true);
        startPolling();
    });
})();
