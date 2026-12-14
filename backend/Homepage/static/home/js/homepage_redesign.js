/**
 * TipsyCart Homepage Redesign Client Script
 * Handles accessible horizontal carousels (Category & Today's Deals with pause-on-interact),
 * Explore Categories tab switching, deals countdown timer, and hero slider controls.
 */
document.addEventListener("DOMContentLoaded", () => {
    const prefersReducedMotion = Boolean(
        window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches
    );
    const teardowns = [];

    function getCardStep(rail, itemSelector, fallbackStep) {
        const firstCard = itemSelector ? rail.querySelector(itemSelector) : rail.firstElementChild;
        if (!firstCard) return fallbackStep;
        const rect = firstCard.getBoundingClientRect();
        const gap = parseFloat(window.getComputedStyle(rail).gap) || 14;
        return rect.width > 0 ? Math.round(rect.width + gap) : fallbackStep;
    }

    /**
     * Stateful target-accumulating rail scroller using a single requestAnimationFrame glide
     * so rapid repeated clicks in either direction accumulate reliably and never stall or wrap mid-burst.
     */
    function createRailScroller(rail, itemSelector, fallbackStep) {
        const DURATION_MS = 280;
        let targetScrollLeft = rail.scrollLeft;
        let startScrollLeft = rail.scrollLeft;
        let startTime = 0;
        let rafId = null;
        let isProgrammatic = false;

        function cancelProgrammatic() {
            if (rafId !== null) {
                cancelAnimationFrame(rafId);
                rafId = null;
            }
            isProgrammatic = false;
            rail.style.scrollBehavior = "";
            rail.style.scrollSnapType = "";
        }

        function easeOutCubic(t) {
            return 1 - Math.pow(1 - t, 3);
        }

        function animateFrame(now) {
            if (!isProgrammatic || !document.contains(rail)) {
                cancelProgrammatic();
                return;
            }
            const elapsed = now - startTime;
            const progress = DURATION_MS > 0 ? Math.min(1, elapsed / DURATION_MS) : 1;
            const eased = easeOutCubic(progress);
            rail.scrollLeft = startScrollLeft + (targetScrollLeft - startScrollLeft) * eased;

            if (progress < 1) {
                rafId = requestAnimationFrame(animateFrame);
            } else {
                rail.scrollLeft = targetScrollLeft;
                cancelProgrammatic();
            }
        }

        function step(direction) {
            const maxScroll = Math.max(0, rail.scrollWidth - rail.clientWidth);
            if (maxScroll <= 4) return;

            const stepSize = getCardStep(rail, itemSelector, fallbackStep);
            const wasProgrammatic = isProgrammatic;
            const base = wasProgrammatic ? targetScrollLeft : rail.scrollLeft;

            let nextTarget;
            if (direction > 0) {
                if (!wasProgrammatic && base >= maxScroll - 8) {
                    nextTarget = 0;
                } else {
                    nextTarget = Math.min(maxScroll, base + stepSize);
                    if (maxScroll - nextTarget <= 6) nextTarget = maxScroll;
                }
            } else {
                if (!wasProgrammatic && base <= 4) {
                    nextTarget = maxScroll;
                } else {
                    nextTarget = Math.max(0, base - stepSize);
                    if (nextTarget <= 6) nextTarget = 0;
                }
            }

            targetScrollLeft = nextTarget;

            if (prefersReducedMotion) {
                cancelProgrammatic();
                rail.scrollLeft = targetScrollLeft;
                return;
            }

            startScrollLeft = rail.scrollLeft;
            startTime = performance.now();
            isProgrammatic = true;
            rail.style.scrollBehavior = "auto";
            rail.style.scrollSnapType = "none";

            if (rafId === null) {
                rafId = requestAnimationFrame(animateFrame);
            }
        }

        return {
            step,
            cancelProgrammatic,
            teardown: cancelProgrammatic
        };
    }

    /**
     * Accessible, leak-free horizontal carousel controller without cloned DOM nodes.
     */
    function setupCarousel({ railSelector, prevBtnSelector, nextBtnSelector, itemSelector, fallbackStep, autoAdvanceMs = 0 }) {
        const rail = document.querySelector(railSelector);
        if (!rail) return;

        const scroller = createRailScroller(rail, itemSelector, fallbackStep);
        const prevBtn = prevBtnSelector ? document.querySelector(prevBtnSelector) : null;
        const nextBtn = nextBtnSelector ? document.querySelector(nextBtnSelector) : null;

        let autoTimer = null;
        let cooldownTimer = null;
        let isHovered = false;
        let isFocused = false;
        let isInteracting = false;

        function pauseTemporarily(delayMs = 4500) {
            isInteracting = true;
            if (cooldownTimer) clearTimeout(cooldownTimer);
            cooldownTimer = setTimeout(() => {
                isInteracting = false;
            }, delayMs);
        }

        function handlePrev(e) {
            e.preventDefault();
            pauseTemporarily();
            scroller.step(-1);
        }

        function handleNext(e) {
            e.preventDefault();
            pauseTemporarily();
            scroller.step(1);
        }

        function handleRailKeydown(e) {
            if (e.key === "ArrowLeft") {
                e.preventDefault();
                pauseTemporarily();
                scroller.step(-1);
            } else if (e.key === "ArrowRight") {
                e.preventDefault();
                pauseTemporarily();
                scroller.step(1);
            }
        }

        function onMouseEnter() { isHovered = true; }
        function onMouseLeave() { isHovered = false; }
        function onFocusIn() { isFocused = true; }
        function onFocusOut(e) {
            if (!rail.contains(e.relatedTarget) && e.relatedTarget !== prevBtn && e.relatedTarget !== nextBtn) {
                isFocused = false;
            }
        }
        function onTouchOrWheel() {
            scroller.cancelProgrammatic();
            pauseTemporarily(4500);
        }

        prevBtn?.addEventListener("click", handlePrev);
        nextBtn?.addEventListener("click", handleNext);
        rail.addEventListener("keydown", handleRailKeydown);
        rail.addEventListener("mouseenter", onMouseEnter);
        rail.addEventListener("mouseleave", onMouseLeave);
        rail.addEventListener("focusin", onFocusIn);
        rail.addEventListener("focusout", onFocusOut);
        rail.addEventListener("touchstart", onTouchOrWheel, { passive: true });
        rail.addEventListener("pointerdown", onTouchOrWheel, { passive: true });
        rail.addEventListener("wheel", onTouchOrWheel, { passive: true });

        if (autoAdvanceMs > 0 && !prefersReducedMotion) {
            autoTimer = setInterval(() => {
                if (!document.contains(rail)) {
                    clearInterval(autoTimer);
                    autoTimer = null;
                    return;
                }
                if (document.hidden || isHovered || isFocused || isInteracting) return;
                if (rail.scrollWidth <= rail.clientWidth + 8) return;
                scroller.step(1);
            }, autoAdvanceMs);
        }

        teardowns.push(() => {
            if (autoTimer) clearInterval(autoTimer);
            if (cooldownTimer) clearTimeout(cooldownTimer);
            scroller.teardown();
            prevBtn?.removeEventListener("click", handlePrev);
            nextBtn?.removeEventListener("click", handleNext);
            rail.removeEventListener("keydown", handleRailKeydown);
            rail.removeEventListener("mouseenter", onMouseEnter);
            rail.removeEventListener("mouseleave", onMouseLeave);
            rail.removeEventListener("focusin", onFocusIn);
            rail.removeEventListener("focusout", onFocusOut);
            rail.removeEventListener("touchstart", onTouchOrWheel);
            rail.removeEventListener("pointerdown", onTouchOrWheel);
            rail.removeEventListener("wheel", onTouchOrWheel);
        });
    }

    // 0. Desktop Hero Promo Carousel (Left/Right Arrow Navigation, No Pagination Dots)
    (function setupDesktopHeroPromoCarousel() {
        const rail = document.getElementById("tc-hero-cat-rail");
        const prevBtn = document.getElementById("tc-hero-prev");
        const nextBtn = document.getElementById("tc-hero-next");
        if (!rail) return;

        const cards = Array.from(rail.querySelectorAll(".tc-hero-cat-card"));
        if (!cards.length) return;

        const scroller = createRailScroller(rail, ".tc-hero-cat-card", 196);
        let autoTimer = null;
        let cooldownTimer = null;
        let isHovered = false;
        let isFocused = false;
        let isInteracting = false;

        function pauseTemporarily(delayMs = 5000) {
            isInteracting = true;
            if (cooldownTimer) clearTimeout(cooldownTimer);
            cooldownTimer = setTimeout(() => {
                isInteracting = false;
            }, delayMs);
        }

        function syncArrowVisibility() {
            const maxScroll = Math.max(0, rail.scrollWidth - rail.clientWidth);
            const hide = maxScroll <= 4;
            if (prevBtn) prevBtn.style.display = hide ? "none" : "";
            if (nextBtn) nextBtn.style.display = hide ? "none" : "";
        }

        function onPrev(e) {
            e.preventDefault();
            pauseTemporarily();
            scroller.step(-1);
        }

        function onNext(e) {
            e.preventDefault();
            pauseTemporarily();
            scroller.step(1);
        }

        function onKeydown(e) {
            if (e.key === "ArrowLeft") {
                e.preventDefault();
                pauseTemporarily();
                scroller.step(-1);
            } else if (e.key === "ArrowRight") {
                e.preventDefault();
                pauseTemporarily();
                scroller.step(1);
            }
        }

        function onMouseEnter() { isHovered = true; }
        function onMouseLeave() { isHovered = false; }
        function onFocusIn() { isFocused = true; }
        function onFocusOut(e) {
            if (!rail.contains(e.relatedTarget) && e.relatedTarget !== prevBtn && e.relatedTarget !== nextBtn) {
                isFocused = false;
            }
        }
        function onInteract() {
            scroller.cancelProgrammatic();
            pauseTemporarily(5000);
        }

        prevBtn?.addEventListener("click", onPrev);
        nextBtn?.addEventListener("click", onNext);
        rail.addEventListener("keydown", onKeydown);
        rail.addEventListener("mouseenter", onMouseEnter);
        rail.addEventListener("mouseleave", onMouseLeave);
        rail.addEventListener("focusin", onFocusIn);
        rail.addEventListener("focusout", onFocusOut);
        rail.addEventListener("touchstart", onInteract, { passive: true });
        rail.addEventListener("pointerdown", onInteract, { passive: true });
        rail.addEventListener("wheel", onInteract, { passive: true });
        window.addEventListener("resize", syncArrowVisibility);

        syncArrowVisibility();

        if (!prefersReducedMotion) {
            autoTimer = setInterval(() => {
                if (!document.contains(rail)) {
                    clearInterval(autoTimer);
                    autoTimer = null;
                    return;
                }
                if (document.hidden || isHovered || isFocused || isInteracting) return;
                if (rail.scrollWidth <= rail.clientWidth + 8) return;
                scroller.step(1);
            }, 4800);
        }

        teardowns.push(() => {
            if (autoTimer) clearInterval(autoTimer);
            if (cooldownTimer) clearTimeout(cooldownTimer);
            scroller.teardown();
            prevBtn?.removeEventListener("click", onPrev);
            nextBtn?.removeEventListener("click", onNext);
            rail.removeEventListener("keydown", onKeydown);
            rail.removeEventListener("mouseenter", onMouseEnter);
            rail.removeEventListener("mouseleave", onMouseLeave);
            rail.removeEventListener("focusin", onFocusIn);
            rail.removeEventListener("focusout", onFocusOut);
            rail.removeEventListener("touchstart", onInteract);
            rail.removeEventListener("pointerdown", onInteract);
            rail.removeEventListener("wheel", onInteract);
            window.removeEventListener("resize", syncArrowVisibility);
        });
    })();

    // 1. Category & Today's Deals Carousels
    setupCarousel({
        railSelector: "#tc-category-rail",
        prevBtnSelector: "#tc-cat-prev",
        nextBtnSelector: "#tc-cat-next",
        itemSelector: ".tc-cat-card-item",
        fallbackStep: 172,
        autoAdvanceMs: 3200
    });

    setupCarousel({
        railSelector: "#tc-deals-rail",
        prevBtnSelector: "#tc-deals-prev",
        nextBtnSelector: "#tc-deals-next",
        itemSelector: ".tc-product-card-wrap",
        fallbackStep: 244,
        autoAdvanceMs: 3600
    });

    // Independent category-wise Explore Our Top Categories carousels
    document.querySelectorAll(".tc-explore-row-carousel").forEach((rowWrap) => {
        const rail = rowWrap.querySelector(".tc-explore-rail");
        const rowPrev = rowWrap.querySelector(".tc-explore-row-prev");
        const rowNext = rowWrap.querySelector(".tc-explore-row-next");
        if (!rail) return;

        const scroller = createRailScroller(rail, ".tc-product-card-wrap", 204);

        const syncEdgeStates = () => {
            const maxScroll = Math.max(0, rail.scrollWidth - rail.clientWidth);
            if (rowPrev) rowPrev.classList.toggle("is-at-edge", rail.scrollLeft <= 4 || maxScroll <= 4);
            if (rowNext) rowNext.classList.toggle("is-at-edge", maxScroll <= 4 || rail.scrollLeft >= maxScroll - 4);
        };

        const onManualScroll = () => scroller.cancelProgrammatic();
        const onPrevClick = (e) => {
            e.preventDefault();
            scroller.step(-1);
        };
        const onNextClick = (e) => {
            e.preventDefault();
            scroller.step(1);
        };

        rowPrev?.addEventListener("click", onPrevClick);
        rowNext?.addEventListener("click", onNextClick);
        rail.addEventListener("scroll", syncEdgeStates, { passive: true });
        rail.addEventListener("touchstart", onManualScroll, { passive: true });
        rail.addEventListener("pointerdown", onManualScroll, { passive: true });
        rail.addEventListener("wheel", onManualScroll, { passive: true });
        window.addEventListener("resize", syncEdgeStates);
        syncEdgeStates();

        teardowns.push(() => {
            scroller.teardown();
            rowPrev?.removeEventListener("click", onPrevClick);
            rowNext?.removeEventListener("click", onNextClick);
            rail.removeEventListener("scroll", syncEdgeStates);
            rail.removeEventListener("touchstart", onManualScroll);
            rail.removeEventListener("pointerdown", onManualScroll);
            rail.removeEventListener("wheel", onManualScroll);
            window.removeEventListener("resize", syncEdgeStates);
        });
    });

    if (window.syncAllCardSteppers) {
        window.syncAllCardSteppers();
    }

    // 2. Today's Deals Countdown Timer
    const countdownEl = document.getElementById("tc-deals-countdown");
    if (countdownEl) {
        const badgeEl = countdownEl.closest(".tc-countdown-badge");
        const dealsMode = badgeEl?.getAttribute("data-deals-mode") || "daily_midnight";
        const dealsEndStr = badgeEl?.getAttribute("data-deals-end") || "";

        function updateCountdown() {
            const now = new Date();
            let targetTime;

            if (dealsMode === "fixed_datetime" && dealsEndStr) {
                targetTime = new Date(dealsEndStr);
            } else {
                targetTime = new Date(now);
                targetTime.setHours(24, 0, 0, 0);
            }

            const diffMs = targetTime - now;
            if (diffMs <= 0) {
                countdownEl.textContent = "00 : 00 : 00";
                return;
            }

            const totalSec = Math.floor(diffMs / 1000);
            const days = Math.floor(totalSec / 86400);
            const hours = Math.floor((totalSec % 86400) / 3600);
            const minutes = Math.floor((totalSec % 3600) / 60);
            const seconds = totalSec % 60;
            const pad = (n) => String(n).padStart(2, "0");

            countdownEl.textContent = days > 0
                ? `${days}d : ${pad(hours)}h : ${pad(minutes)}m : ${pad(seconds)}s`
                : `${pad(hours)} : ${pad(minutes)} : ${pad(seconds)}`;
        }
        updateCountdown();
        const countdownTimer = setInterval(updateCountdown, 1000);
        teardowns.push(() => clearInterval(countdownTimer));
    }

    window.addEventListener("pagehide", () => {
        teardowns.forEach((fn) => fn());
    }, { once: true });

    // 4. First-Order Offer Copy Code Button
    document.querySelectorAll(".tc-offer-code-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
            const code = btn.getAttribute("data-copy-code") || "";
            if (!code) return;
            const statusEl = btn.parentElement?.querySelector(".tc-copy-status");
            let copied = false;
            try {
                if (navigator.clipboard && navigator.clipboard.writeText) {
                    await navigator.clipboard.writeText(code);
                    copied = true;
                }
            } catch (err) {
                copied = false;
            }
            if (!copied) {
                try {
                    const tmp = document.createElement("textarea");
                    tmp.value = code;
                    tmp.setAttribute("readonly", "");
                    tmp.style.position = "absolute";
                    tmp.style.left = "-9999px";
                    document.body.appendChild(tmp);
                    tmp.select();
                    copied = document.execCommand("copy");
                    document.body.removeChild(tmp);
                } catch (err2) {
                    copied = false;
                }
            }
            if (copied) {
                btn.classList.add("is-copied");
                if (statusEl) statusEl.textContent = `Copied ${code}! Apply at checkout.`;
                setTimeout(() => {
                    btn.classList.remove("is-copied");
                    if (statusEl) statusEl.textContent = "";
                }, 2200);
            } else if (statusEl) {
                statusEl.textContent = `Use code ${code} at checkout.`;
            }
        });
    });
});
