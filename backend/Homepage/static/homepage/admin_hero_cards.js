(function () {
    "use strict";

    function getCsrfToken() {
        const input = document.querySelector("input[name='csrfmiddlewaretoken']");
        if (input && input.value) return input.value;
        const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
        return match ? decodeURIComponent(match[1]) : "";
    }

    document.addEventListener("DOMContentLoaded", function () {
        const resultTable = document.getElementById("result_list");
        const tbody = resultTable ? resultTable.querySelector("tbody") : null;
        if (!tbody) return;

        const rows = Array.from(tbody.querySelectorAll("tr")).filter((r) => r.querySelector(".tc-drag-handle"));
        if (!rows.length) return;

        // Add subtle drag-and-drop guidance bar above changelist table
        const resultsWrap = resultTable.closest(".results") || resultTable.parentElement;
        let statusEl = null;
        if (resultsWrap) {
            const bar = document.createElement("div");
            bar.className = "tc-drag-hint-bar";
            bar.innerHTML =
                '<span>⋮⋮ Drag and drop rows to reorder Hero &amp; Promo Cards (or edit Display order directly).</span>' +
                '<span id="tc-hero-reorder-status" class="tc-reorder-status" aria-live="polite"></span>';
            resultsWrap.insertBefore(bar, resultTable);
            statusEl = document.getElementById("tc-hero-reorder-status");
        }

        let draggedRow = null;

        function getOrderedIds() {
            return Array.from(tbody.querySelectorAll("tr"))
                .map((row) => {
                    const handle = row.querySelector(".tc-drag-handle");
                    return handle ? Number(handle.dataset.cardId) : null;
                })
                .filter((id) => Number.isInteger(id) && id > 0);
        }

        function syncOrderInputs() {
            const currentRows = Array.from(tbody.querySelectorAll("tr"));
            currentRows.forEach((row, idx) => {
                const orderInput = row.querySelector("input[name$='-display_order']");
                if (orderInput) {
                    orderInput.value = String(idx + 1);
                }
            });
        }

        async function persistOrder() {
            const orderedIds = getOrderedIds();
            if (!orderedIds.length) return;
            syncOrderInputs();

            const basePath = window.location.pathname.endsWith("/")
                ? window.location.pathname
                : window.location.pathname + "/";
            const reorderUrl = basePath + "reorder/";

            if (statusEl) {
                statusEl.classList.remove("is-error");
                statusEl.textContent = "Saving order...";
            }

            try {
                const resp = await fetch(reorderUrl, {
                    method: "POST",
                    credentials: "same-origin",
                    headers: {
                        "Content-Type": "application/json",
                        "X-CSRFToken": getCsrfToken()
                    },
                    body: JSON.stringify({ ordered_ids: orderedIds })
                });
                const data = await resp.json();
                if (!resp.ok || !data.ok) {
                    throw new Error(data.error || "Failed to save order");
                }
                if (statusEl) {
                    statusEl.classList.remove("is-error");
                    statusEl.textContent = "✓ Order saved";
                }
            } catch (err) {
                if (statusEl) {
                    statusEl.classList.add("is-error");
                    statusEl.textContent = "Could not save order — click Save button below.";
                }
            }
        }

        rows.forEach((row) => {
            row.setAttribute("draggable", "true");

            row.addEventListener("dragstart", (e) => {
                draggedRow = row;
                row.classList.add("tc-dragging");
                if (e.dataTransfer) {
                    e.dataTransfer.effectAllowed = "move";
                    e.dataTransfer.setData("text/plain", row.querySelector(".tc-drag-handle")?.dataset.cardId || "");
                }
            });

            row.addEventListener("dragend", () => {
                row.classList.remove("tc-dragging");
                tbody.querySelectorAll("tr.tc-drag-over").forEach((r) => r.classList.remove("tc-drag-over"));
                draggedRow = null;
            });

            row.addEventListener("dragover", (e) => {
                e.preventDefault();
                if (!draggedRow || draggedRow === row) return;
                row.classList.add("tc-drag-over");
            });

            row.addEventListener("dragleave", () => {
                row.classList.remove("tc-drag-over");
            });

            row.addEventListener("drop", (e) => {
                e.preventDefault();
                row.classList.remove("tc-drag-over");
                if (!draggedRow || draggedRow === row) return;

                const allRows = Array.from(tbody.querySelectorAll("tr"));
                const draggedIdx = allRows.indexOf(draggedRow);
                const targetIdx = allRows.indexOf(row);
                if (draggedIdx < targetIdx) {
                    row.after(draggedRow);
                } else {
                    row.before(draggedRow);
                }
                persistOrder();
            });
        });
    });
})();
