(function () {
    function buildEyeSvg(isVisible) {
        if (isVisible) {
            return '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"></path><line x1="1" y1="1" x2="23" y2="23"></line></svg>';
        }
        return '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path><circle cx="12" cy="12" r="3"></circle></svg>';
    }

    function attachPasswordToggle(input) {
        if (!input || input.dataset.tcEyeAttached === "1") return;
        const parent = input.parentElement;
        if (!parent) return;

        // Do not double-wrap if an explicit custom toggle already sits inside the parent wrapper
        if (parent.querySelector(".toggle-password, .toggle-password-btn, .tc-pwd-toggle")) {
            input.dataset.tcEyeAttached = "1";
            return;
        }

        const wrap = document.createElement("div");
        wrap.className = "tc-pwd-wrap";
        wrap.style.position = "relative";
        wrap.style.display = "flex";
        wrap.style.alignItems = "center";
        wrap.style.width = "100%";

        input.parentNode.insertBefore(wrap, input);
        wrap.appendChild(input);

        input.style.width = "100%";
        input.style.paddingRight = "42px";
        input.dataset.tcEyeAttached = "1";

        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "tc-pwd-toggle toggle-password-btn";
        btn.setAttribute("aria-label", "Show password");
        btn.setAttribute("aria-pressed", "false");
        btn.title = "Show password";
        btn.style.position = "absolute";
        btn.style.right = "10px";
        btn.style.top = "50%";
        btn.style.transform = "translateY(-50%)";
        btn.style.background = "transparent";
        btn.style.border = "0";
        btn.style.padding = "4px";
        btn.style.cursor = "pointer";
        btn.style.color = "#64748b";
        btn.style.display = "inline-flex";
        btn.style.alignItems = "center";
        btn.style.justifyContent = "center";
        btn.innerHTML = buildEyeSvg(false);

        btn.addEventListener("click", function () {
            const reveal = input.type === "password";
            input.type = reveal ? "text" : "password";
            btn.setAttribute("aria-label", reveal ? "Hide password" : "Show password");
            btn.setAttribute("aria-pressed", reveal ? "true" : "false");
            btn.title = reveal ? "Hide password" : "Show password";
            btn.innerHTML = buildEyeSvg(reveal);
        });

        wrap.appendChild(btn);
    }

    function initAllPasswordToggles() {
        const inputs = document.querySelectorAll('input[type="password"]');
        inputs.forEach(attachPasswordToggle);
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initAllPasswordToggles);
    } else {
        initAllPasswordToggles();
    }
})();
