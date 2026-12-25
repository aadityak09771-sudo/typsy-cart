(function () {
    "use strict";

    var cfgEl = document.getElementById("tc-portal-pwa-config");
    if (!cfgEl) return;

    var swUrl = cfgEl.getAttribute("data-sw-url") || "";
    var scope = cfgEl.getAttribute("data-scope") || "";
    var portalName = cfgEl.getAttribute("data-portal-name") || "Portal App";
    var installBtn = document.getElementById("tc-pwa-install-btn");
    var updateBanner = document.getElementById("tc-pwa-update-banner");
    var updateReloadBtn = document.getElementById("tc-pwa-update-reload");
    var iosHint = document.getElementById("tc-pwa-ios-hint");
    var iosHintClose = document.getElementById("tc-pwa-ios-hint-close");

    var deferredPrompt = null;
    var isStandalone =
        (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) ||
        window.navigator.standalone === true;

    function isIosSafari() {
        var ua = window.navigator.userAgent || "";
        var isIos = /iP(hone|ad|od)/.test(ua);
        var isWebkit = /WebKit/.test(ua);
        return isIos && isWebkit && !/CriOS|FxiOS|EdgiOS/.test(ua);
    }

    function showInstallButton() {
        if (installBtn && !isStandalone) {
            installBtn.hidden = false;
        }
    }

    window.addEventListener("beforeinstallprompt", function (event) {
        event.preventDefault();
        deferredPrompt = event;
        showInstallButton();
    });

    if (isIosSafari() && !isStandalone) {
        showInstallButton();
    }

    window.addEventListener("appinstalled", function () {
        deferredPrompt = null;
        if (installBtn) installBtn.hidden = true;
        if (iosHint) iosHint.hidden = true;
    });

    if (installBtn) {
        installBtn.addEventListener("click", async function () {
            if (deferredPrompt) {
                installBtn.disabled = true;
                try {
                    await deferredPrompt.prompt();
                    var choice = await deferredPrompt.userChoice;
                    if (choice && choice.outcome === "accepted") {
                        installBtn.hidden = true;
                    }
                } catch (_err) {
                    // Ignore prompt dismissal errors
                } finally {
                    deferredPrompt = null;
                    installBtn.disabled = false;
                }
                return;
            }
            if (isIosSafari() && iosHint) {
                iosHint.hidden = !iosHint.hidden;
            }
        });
    }

    if (iosHintClose && iosHint) {
        iosHintClose.addEventListener("click", function () {
            iosHint.hidden = true;
        });
    }

    if ("serviceWorker" in navigator && swUrl && scope) {
        var hadController = !!navigator.serviceWorker.controller;
        var refreshing = false;

        navigator.serviceWorker.addEventListener("controllerchange", function () {
            if (!hadController) {
                hadController = true;
                return;
            }
            if (updateBanner) {
                updateBanner.hidden = false;
            } else if (!refreshing) {
                refreshing = true;
                window.location.reload();
            }
        });

        window.addEventListener("load", function () {
            navigator.serviceWorker
                .register(swUrl, { scope: scope, updateViaCache: "none" })
                .then(function (reg) {
                    if (typeof reg.update === "function") {
                        reg.update().catch(function () {});
                    }
                })
                .catch(function () {
                    // Ignore registration issues in unsupported browsers
                });
        });
    }

    if (updateReloadBtn) {
        updateReloadBtn.addEventListener("click", function () {
            window.location.reload();
        });
    }

    // Clear portal SW caches cleanly on logout so zero client data lingers.
    document.querySelectorAll("[data-portal-logout]").forEach(function (el) {
        var evt = el.tagName === "FORM" ? "submit" : "click";
        el.addEventListener(evt, function () {
            if ("serviceWorker" in navigator && navigator.serviceWorker.controller) {
                try {
                    navigator.serviceWorker.controller.postMessage({
                        type: "CLEAR_PORTAL_CACHE",
                        portal: portalName,
                    });
                } catch (_err) {}
            }
        });
    });
})();
