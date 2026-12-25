document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("checkout-form");
    const itemsContainer = document.getElementById("checkout-items");
    const totalElement = document.getElementById("checkout-total");
    const billItemTotalEl = document.getElementById("bill-item-total");
    const billTipRow = document.getElementById("bill-tip-row");
    const billTipValEl = document.getElementById("bill-tip-val");
    const message = document.getElementById("checkout-message");
    const submitButton = document.getElementById("place-order-button");

    let cartItems = [];
    let currentRawTotal = 0;
    let appliedCoupon = null;
    let currentTip = 0;
    let addressAutoSynced = true;
    let pendingPayload = null;
    let activeIdempotencyKey = "";

    const couponInput = document.getElementById("coupon-code-input");
    const applyCouponBtn = document.getElementById("apply-coupon-btn");
    const couponFeedback = document.getElementById("coupon-feedback");
    const discountRow = document.getElementById("discount-row");
    const discountCodeBadge = document.getElementById("discount-code-badge");
    const discountAmountVal = document.getElementById("discount-amount-val");

    const addrTypeInput = document.getElementById("address_label");
    const addrTypePills = document.getElementById("tc-addr-type-pills");
    const houseInput = document.getElementById("house_flat_number");
    const floorInput = document.getElementById("floor_number");
    const streetInput = document.getElementById("building_street");
    const areaInput = document.getElementById("area_locality");
    const addressSummaryInput = document.getElementById("address");
    const instructionsInput = document.getElementById("delivery_instructions");
    const instrChipsWrap = document.getElementById("tc-instruction-chips");

    const photoInput = document.getElementById("building-photo-input");
    const photoPickBtn = document.getElementById("building-photo-pick-btn");
    const photoTokenInput = document.getElementById("building_photo_token");
    const photoPreviewWrap = document.getElementById("building-photo-preview-wrap");
    const photoPreviewImg = document.getElementById("building-photo-preview-img");
    const photoStatusEl = document.getElementById("building-photo-status");
    const photoRemoveBtn = document.getElementById("building-photo-remove-btn");
    const photoErrorEl = document.getElementById("building-photo-error");

    const tipPillsWrap = document.getElementById("tc-tip-pills");
    const tipCustomWrap = document.getElementById("tc-tip-custom-wrap");
    const tipCustomInput = document.getElementById("tc-tip-custom-input");
    const tipErrorEl = document.getElementById("tc-tip-error");

    const confirmModal = document.getElementById("address-confirm-modal");
    const confirmAddrType = document.getElementById("confirm-addr-type");
    const confirmAddrText = document.getElementById("confirm-addr-text");
    const confirmReceiverLine = document.getElementById("confirm-receiver-line");
    const confirmInstrLine = document.getElementById("confirm-instr-line");
    const confirmPhotoLine = document.getElementById("confirm-photo-line");
    const confirmTotalText = document.getElementById("confirm-total-text");
    const confirmEditBtn = document.getElementById("confirm-addr-edit-btn");
    const confirmSubmitBtn = document.getElementById("confirm-addr-submit-btn");

    function getCookie(name) {
        const prefix = `${name}=`;
        const cookie = document.cookie.split("; ").find(row => row.startsWith(prefix));
        return cookie ? decodeURIComponent(cookie.slice(prefix.length)) : "";
    }

    function generateIdempotencyKey() {
        return `tc_web_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
    }

    function resetIdempotencyKey() {
        activeIdempotencyKey = "";
    }

    function showMessage(text, isError = true) {
        if (!message) return;
        message.textContent = text;
        message.style.color = isError ? "#B91C1C" : "#15803D";
    }

    async function requestJSON(url, options = {}) {
        const response = await fetch(url, {
            credentials: "same-origin",
            ...options,
            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": getCookie("csrftoken"),
                ...(options.headers || {}),
            },
        });
        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.error || "Something went wrong.");
        }
        return data;
    }

    function recomputeBillTotals() {
        const discount = appliedCoupon ? Number(appliedCoupon.discount_amount || 0) : 0;
        const discounted = Math.max(currentRawTotal - discount, 0);
        const payable = discounted + currentTip;

        if (billItemTotalEl) billItemTotalEl.textContent = currentRawTotal.toFixed(2);
        if (billTipRow && billTipValEl) {
            billTipRow.style.display = currentTip > 0 ? "flex" : "none";
            billTipValEl.textContent = currentTip.toFixed(2);
        }
        if (totalElement) totalElement.textContent = payable.toFixed(2);
    }

    function composeStructuredSummary() {
        const parts = [];
        const h = (houseInput?.value || "").trim();
        const f = (floorInput?.value || "").trim();
        const b = (streetInput?.value || "").trim();
        const a = (areaInput?.value || "").trim();
        if (h) parts.push(h);
        if (f) parts.push(f.toLowerCase().includes("floor") ? f : `Floor ${f}`);
        if (b) parts.push(b);
        if (a) parts.push(a);
        return parts.join(", ");
    }

    [houseInput, floorInput, streetInput, areaInput].forEach(el => {
        if (!el) return;
        el.addEventListener("input", () => {
            resetIdempotencyKey();
            if (addressAutoSynced && addressSummaryInput) {
                const composed = composeStructuredSummary();
                if (composed) addressSummaryInput.value = composed;
            }
        });
    });

    if (addressSummaryInput) {
        if (addressSummaryInput.value.trim()) {
            addressAutoSynced = false;
        }
        addressSummaryInput.addEventListener("input", () => {
            resetIdempotencyKey();
            addressAutoSynced = addressSummaryInput.value.trim() === "" || addressSummaryInput.value.trim() === composeStructuredSummary();
        });
    }

    function setAddressType(typeVal) {
        const normalized = (typeVal || "House").trim();
        if (addrTypeInput) addrTypeInput.value = normalized;
        if (addrTypePills) {
            addrTypePills.querySelectorAll(".tc-type-pill").forEach(btn => {
                btn.classList.toggle("active", btn.dataset.type.toLowerCase() === normalized.toLowerCase());
            });
        }
    }

    if (addrTypePills) {
        setAddressType(addrTypeInput?.value || "House");
        addrTypePills.addEventListener("click", (e) => {
            const btn = e.target.closest(".tc-type-pill");
            if (!btn) return;
            setAddressType(btn.dataset.type);
        });
    }

    if (instrChipsWrap && instructionsInput) {
        instrChipsWrap.addEventListener("click", (e) => {
            const chip = e.target.closest(".tc-instr-chip");
            if (!chip) return;
            const phrase = chip.dataset.text || "";
            const current = instructionsInput.value.trim();
            if (!current) {
                instructionsInput.value = phrase;
                chip.classList.add("active");
                return;
            }
            const parts = current.split(";").map(s => s.trim()).filter(Boolean);
            const idx = parts.findIndex(p => p.toLowerCase() === phrase.toLowerCase());
            if (idx >= 0) {
                parts.splice(idx, 1);
                chip.classList.remove("active");
            } else {
                parts.push(phrase);
                chip.classList.add("active");
            }
            instructionsInput.value = parts.join("; ").slice(0, 250);
        });
    }

    // Rider Tip Controls
    if (tipPillsWrap) {
        tipPillsWrap.addEventListener("click", (e) => {
            const btn = e.target.closest(".tc-tip-pill");
            if (!btn) return;
            resetIdempotencyKey();
            tipPillsWrap.querySelectorAll(".tc-tip-pill").forEach(p => p.classList.remove("active"));
            btn.classList.add("active");
            if (tipErrorEl) tipErrorEl.style.display = "none";

            if (btn.dataset.tip === "custom") {
                if (tipCustomWrap) tipCustomWrap.style.display = "block";
                const raw = Number(tipCustomInput?.value || 0);
                currentTip = Number.isFinite(raw) && raw >= 0 && raw <= 500 ? raw : 0;
            } else {
                if (tipCustomWrap) tipCustomWrap.style.display = "none";
                currentTip = Number(btn.dataset.tip || 0);
            }
            recomputeBillTotals();
        });
    }

    if (tipCustomInput) {
        tipCustomInput.addEventListener("input", () => {
            resetIdempotencyKey();
            const val = Number(tipCustomInput.value || 0);
            if (val < 0 || val > 500 || !Number.isFinite(val)) {
                if (tipErrorEl) {
                    tipErrorEl.textContent = "Rider tip must be between ₹0 and ₹500.";
                    tipErrorEl.style.display = "block";
                }
                return;
            }
            if (tipErrorEl) tipErrorEl.style.display = "none";
            currentTip = Math.round(val * 100) / 100;
            recomputeBillTotals();
        });
    }

    // Building Photo Staging
    if (photoPickBtn && photoInput) {
        photoPickBtn.addEventListener("click", () => photoInput.click());
        photoInput.addEventListener("change", async () => {
            const file = photoInput.files && photoInput.files[0];
            if (!file) return;
            if (photoErrorEl) photoErrorEl.style.display = "none";

            if (file.size > 3 * 1024 * 1024) {
                if (photoErrorEl) {
                    photoErrorEl.textContent = "Photo must be 3 MB or smaller.";
                    photoErrorEl.style.display = "block";
                }
                photoInput.value = "";
                return;
            }

            const fd = new FormData();
            fd.append("photo", file);
            if (photoTokenInput?.value) {
                fd.append("replace_token", photoTokenInput.value);
            }
            photoPickBtn.disabled = true;
            photoPickBtn.textContent = "Uploading...";
            try {
                const res = await fetch("/orders/api/building-photo/stage/", {
                    method: "POST",
                    credentials: "same-origin",
                    headers: { "X-CSRFToken": getCookie("csrftoken") },
                    body: fd,
                });
                const data = await res.json();
                if (!res.ok || !data.success) {
                    throw new Error(data.error || "Could not upload photo.");
                }
                if (photoTokenInput) photoTokenInput.value = data.token;
                if (photoPreviewImg) photoPreviewImg.src = data.preview_path || data.preview_url;
                if (photoPreviewWrap) photoPreviewWrap.style.display = "flex";
                if (photoStatusEl) photoStatusEl.textContent = "Photo ready for rider reference";
                photoPickBtn.textContent = "Change Photo";
            } catch (err) {
                if (photoErrorEl) {
                    photoErrorEl.textContent = err.message;
                    photoErrorEl.style.display = "block";
                }
                photoPickBtn.textContent = "📷 Upload Photo";
            } finally {
                photoPickBtn.disabled = false;
                photoInput.value = "";
            }
        });
    }

    if (photoRemoveBtn) {
        photoRemoveBtn.addEventListener("click", async () => {
            const token = photoTokenInput?.value || "";
            if (token) {
                await fetch(`/orders/api/building-photo/stage/${encodeURIComponent(token)}/delete/`, {
                    method: "POST",
                    credentials: "same-origin",
                    headers: { "X-CSRFToken": getCookie("csrftoken") },
                }).catch(() => {});
            }
            if (photoTokenInput) photoTokenInput.value = "";
            if (photoPreviewImg) photoPreviewImg.src = "";
            if (photoPreviewWrap) photoPreviewWrap.style.display = "none";
            if (photoPickBtn) photoPickBtn.textContent = "📷 Upload Photo";
        });
    }

    // Apply Coupon
    if (applyCouponBtn) {
        applyCouponBtn.addEventListener("click", async () => {
            const code = (couponInput?.value || "").trim().toUpperCase();
            if (!code) {
                if (couponFeedback) {
                    couponFeedback.textContent = "Please enter a coupon code.";
                    couponFeedback.style.color = "#DC2626";
                }
                return;
            }
            resetIdempotencyKey();
            applyCouponBtn.disabled = true;
            applyCouponBtn.textContent = "Checking...";
            try {
                const res = await requestJSON("/orders/api/apply-coupon/", {
                    method: "POST",
                    body: JSON.stringify({ code, rider_tip: currentTip }),
                });
                appliedCoupon = res;
                if (couponFeedback) {
                    couponFeedback.textContent = res.message || `Coupon ${res.code} applied!`;
                    couponFeedback.style.color = "#16A34A";
                }
                if (discountRow) {
                    discountRow.style.display = "flex";
                    discountCodeBadge.textContent = res.code;
                    discountAmountVal.textContent = res.discount_amount;
                }
                recomputeBillTotals();
            } catch (err) {
                appliedCoupon = null;
                if (couponFeedback) {
                    couponFeedback.textContent = err.message;
                    couponFeedback.style.color = "#DC2626";
                }
                if (discountRow) discountRow.style.display = "none";
                recomputeBillTotals();
            } finally {
                applyCouponBtn.disabled = false;
                applyCouponBtn.textContent = "Apply";
            }
        });
    }

    async function loadCart() {
        itemsContainer.textContent = "Loading your cart...";
        try {
            const data = await requestJSON("/orders/cart/", { method: "GET", headers: {} });
            cartItems = data.items || [];
            itemsContainer.replaceChildren();

            if (cartItems.length === 0) {
                try {
                    const localSaved = JSON.parse(localStorage.getItem("tipsy_cart_website_guest_v1") || "[]");
                    if (Array.isArray(localSaved) && localSaved.length > 0) {
                        for (const it of localSaved) {
                            if (it.id && it.quantity) {
                                await fetch("/orders/cart/add/", {
                                    method: "POST",
                                    credentials: "same-origin",
                                    headers: {
                                        "Content-Type": "application/json",
                                        "X-CSRFToken": getCookie("csrftoken") || "",
                                    },
                                    body: JSON.stringify({
                                        product_id: it.id,
                                        quantity: it.quantity,
                                        variant_id: it.variant_id || null,
                                    }),
                                });
                            }
                        }
                        const refetched = await requestJSON("/orders/cart/", { method: "GET", headers: {} });
                        if (refetched.items && refetched.items.length > 0) {
                            cartItems = refetched.items;
                        }
                    }
                } catch (e) {}
            }

            if (cartItems.length === 0) {
                const empty = document.createElement("p");
                empty.textContent = "Your cart is empty. Please add products first.";
                itemsContainer.appendChild(empty);
                currentRawTotal = 0;
                recomputeBillTotals();
                submitButton.disabled = true;
                return;
            }

            let total = 0;
            let hasOutOfStock = false;

            cartItems.forEach(item => {
                const price = Number(item.price);
                const quantity = Number(item.quantity);
                total += price * quantity;
                const itemInStock = item.in_stock !== false;
                if (!itemInStock) hasOutOfStock = true;

                const row = document.createElement("div");
                row.className = "checkout-item";

                const nameWrap = document.createElement("span");
                nameWrap.style.cssText = "display:inline-flex;flex-direction:column;gap:3px;";
                const name = document.createElement("span");
                const itemLabel = item.variant_title ? `${item.name} (${item.variant_title})` : (item.full_name || item.name);
                name.textContent = `${itemLabel} × ${quantity}`;
                const badge = document.createElement("span");
                badge.className = `tc-stock-badge ${itemInStock ? "in-stock" : "out-of-stock"}`;
                badge.style.width = "fit-content";
                badge.textContent = itemInStock ? "IN STOCK" : "OUT OF STOCK";
                nameWrap.append(name, badge);

                const subtotal = document.createElement("span");
                subtotal.textContent = `₹${(price * quantity).toFixed(2)}`;
                row.append(nameWrap, subtotal);
                itemsContainer.appendChild(row);
            });

            currentRawTotal = total;
            if (hasOutOfStock) {
                submitButton.disabled = true;
                showMessage("Some items in your cart are currently OUT OF STOCK. Please remove them before placing your order.");
            } else {
                submitButton.disabled = false;
            }

            if (appliedCoupon) {
                try {
                    const rec = await requestJSON("/orders/api/apply-coupon/", {
                        method: "POST",
                        body: JSON.stringify({ code: appliedCoupon.code, rider_tip: currentTip }),
                    });
                    appliedCoupon = rec;
                    if (discountAmountVal) discountAmountVal.textContent = rec.discount_amount;
                } catch (e) {
                    appliedCoupon = null;
                    if (discountRow) discountRow.style.display = "none";
                }
            }
            recomputeBillTotals();
        } catch (error) {
            itemsContainer.textContent = error.message;
            submitButton.disabled = true;
        }
    }

    function buildCheckoutPayload() {
        const formData = new FormData(form);
        const houseFlat = (formData.get("house_flat_number") || "").toString().trim();
        const floorNum = (formData.get("floor_number") || "").toString().trim();
        const buildingStreet = (formData.get("building_street") || "").toString().trim();
        const areaLocality = (formData.get("area_locality") || "").toString().trim();
        let addrSummary = (formData.get("address") || "").toString().trim();
        if (!addrSummary) {
            addrSummary = composeStructuredSummary();
            if (addressSummaryInput) addressSummaryInput.value = addrSummary;
        }

        if (!activeIdempotencyKey) {
            activeIdempotencyKey = generateIdempotencyKey();
        }

        const payload = {
            full_name: (formData.get("full_name") || "").toString().trim(),
            phone: (formData.get("phone") || "").toString().trim(),
            address_label: (formData.get("address_label") || "House").toString().trim(),
            house_flat_number: houseFlat,
            floor_number: floorNum,
            building_street: buildingStreet,
            area_locality: areaLocality,
            address: addrSummary,
            city: (formData.get("city") || "").toString().trim(),
            state: (formData.get("state") || "").toString().trim(),
            pincode: (formData.get("pincode") || "").toString().trim(),
            delivery_instructions: (formData.get("delivery_instructions") || "").toString().trim(),
            rider_tip: currentTip.toFixed(2),
            building_photo_token: (formData.get("building_photo_token") || "").toString().trim(),
            idempotency_key: activeIdempotencyKey,
            payment_method: "COD",
            coupon_code: appliedCoupon ? appliedCoupon.code : "",
        };

        const rawLat = (formData.get("delivery_latitude") || "").toString().trim();
        const rawLng = (formData.get("delivery_longitude") || "").toString().trim();
        const savedAddrId = (formData.get("saved_address_id") || "").toString().trim();
        if (rawLat && rawLng) {
            payload.delivery_latitude = rawLat;
            payload.delivery_longitude = rawLng;
        }
        if (savedAddrId) {
            payload.delivery_address_id = Number(savedAddrId);
        }
        return payload;
    }

    async function executeOrderSubmission(payload) {
        if (confirmSubmitBtn) {
            confirmSubmitBtn.disabled = true;
            confirmSubmitBtn.textContent = "Placing Order...";
        }
        submitButton.disabled = true;
        submitButton.textContent = "Placing Order...";

        try {
            const result = await requestJSON("/orders/checkout/place-order/", {
                method: "POST",
                body: JSON.stringify(payload),
            });

            if (confirmModal) confirmModal.style.display = "none";
            resetIdempotencyKey();

            const modal = document.getElementById("order-success-modal");
            if (modal) {
                document.getElementById("modal-order-id").textContent = `#${result.order_id}`;
                document.getElementById("modal-order-total").textContent = `₹${result.total_amount}`;
                document.getElementById("modal-delivery-address").textContent =
                    result.delivery_address || `${payload.full_name}, ${payload.address}, ${payload.city} - ${payload.pincode}`;

                const trackBtn = document.getElementById("modal-track-btn");
                if (trackBtn) {
                    trackBtn.href = result.redirect_url || `/dashboard/?order_placed=${result.order_id}#active-tracking`;
                }

                const itemsListEl = document.getElementById("modal-items-list");
                const itemsToShow = result.items && result.items.length ? result.items : cartItems;
                if (itemsListEl && itemsToShow.length) {
                    itemsListEl.innerHTML = itemsToShow.map(item => {
                        const itemName = item.name || item.product_name || "Product";
                        const varLabel = item.variant_title || item.variant_name || "";
                        const itemDisplayName = varLabel ? `${itemName} (${varLabel})` : itemName;
                        const itemQty = item.quantity || 1;
                        const itemPrice = item.price ? Number(item.price).toFixed(2) : "0.00";
                        const itemSub = item.subtotal ? Number(item.subtotal).toFixed(2) : (Number(itemPrice) * itemQty).toFixed(2);
                        const itemImg = item.image_url
                            ? `<img src="${item.image_url}" alt="${itemName}" class="modal-item-thumb">`
                            : `<span class="modal-item-thumb">🛍️</span>`;
                        return `
                            <div class="modal-item-row">
                                ${itemImg}
                                <div class="modal-item-meta">
                                    <strong>${itemDisplayName}</strong><br>
                                    <small>Qty: ${itemQty} &bull; ₹${itemPrice} each</small>
                                </div>
                                <strong style="color: #0F2544; font-size: 13px;">₹${itemSub}</strong>
                            </div>
                        `;
                    }).join("");
                }

                if (result.step_info) {
                    const stepBadge = document.getElementById("modal-step-badge");
                    if (stepBadge) {
                        stepBadge.textContent = `Stage ${result.step_info.step_num} of ${result.step_info.total_steps} • ${result.step_info.stage_title}`;
                    }
                }
                modal.style.display = "flex";
            }

            if (window.TipsyCartSound && result.order_id) {
                window.TipsyCartSound.play("order_success", `order_placed_${result.order_id}`);
            }

            try {
                localStorage.removeItem("tipsy_cart_website_guest_v1");
                if (window.updateGlobalCart) window.updateGlobalCart([]);
            } catch (e) {}

            if (document.getElementById("save_address_for_later")?.checked) {
                fetch("/api/customer/addresses/", {
                    method: "POST",
                    credentials: "same-origin",
                    headers: {
                        "Content-Type": "application/json",
                        "X-CSRFToken": getCookie("csrftoken"),
                    },
                    body: JSON.stringify({
                        label: payload.address_label || "House",
                        full_name: payload.full_name,
                        phone: payload.phone,
                        house_flat_number: payload.house_flat_number,
                        floor_number: payload.floor_number,
                        building_street: payload.building_street,
                        area_locality: payload.area_locality,
                        delivery_instructions: payload.delivery_instructions,
                        address_line: payload.address,
                        city: payload.city,
                        state: payload.state,
                        pincode: payload.pincode,
                        latitude: payload.delivery_latitude || null,
                        longitude: payload.delivery_longitude || null,
                    }),
                }).catch(() => {});
            }

            form.reset();
            if (photoTokenInput) photoTokenInput.value = "";
            if (photoPreviewWrap) photoPreviewWrap.style.display = "none";
            currentTip = 0;
            await loadCart();
        } catch (error) {
            if (confirmModal) confirmModal.style.display = "none";
            showMessage(error.message);
        } finally {
            if (confirmSubmitBtn) {
                confirmSubmitBtn.disabled = false;
                confirmSubmitBtn.textContent = "Confirm & Place Order";
            }
            submitButton.textContent = "Review & Place COD Order";
            submitButton.disabled = cartItems.length === 0;
        }
    }

    form.addEventListener("submit", (event) => {
        event.preventDefault();
        showMessage("");

        if (cartItems.length === 0) {
            showMessage("Your cart is empty.");
            return;
        }

        if (!addressSummaryInput?.value.trim()) {
            const composed = composeStructuredSummary();
            if (composed && addressSummaryInput) addressSummaryInput.value = composed;
        }

        if (!form.reportValidity()) {
            return;
        }

        if (currentTip < 0 || currentTip > 500) {
            showMessage("Rider tip must be between ₹0 and ₹500.");
            return;
        }

        const latInput = document.getElementById("delivery_latitude");
        const lngInput = document.getElementById("delivery_longitude");
        const rawLat = (latInput?.value || "").trim();
        const rawLng = (lngInput?.value || "").trim();
        const numLat = Number(rawLat);
        const numLng = Number(rawLng);
        if (!rawLat || !rawLng || !Number.isFinite(numLat) || !Number.isFinite(numLng)) {
            showMessage("Please capture your GPS pin or click 'Choose Kanpur Area / Pin' above to verify 10 km Kanpur delivery eligibility. Your manual address fields will be kept.");
            const openLocBtnEl = document.getElementById("checkout-open-loc-btn");
            if (openLocBtnEl) openLocBtnEl.focus();
            else if (checkoutGpsBtn) checkoutGpsBtn.focus();
            return;
        }

        pendingPayload = buildCheckoutPayload();
        if (confirmModal) {
            if (confirmAddrType) confirmAddrType.textContent = pendingPayload.address_label || "House";
            if (confirmAddrText) {
                confirmAddrText.textContent = `${pendingPayload.address}, ${pendingPayload.city}, ${pendingPayload.state} - ${pendingPayload.pincode}`;
            }
            if (confirmReceiverLine) {
                confirmReceiverLine.textContent = `${pendingPayload.full_name} • +91 ${pendingPayload.phone}`;
            }
            if (confirmInstrLine) {
                if (pendingPayload.delivery_instructions) {
                    confirmInstrLine.textContent = `Instructions: ${pendingPayload.delivery_instructions}`;
                    confirmInstrLine.style.display = "block";
                } else {
                    confirmInstrLine.style.display = "none";
                }
            }
            if (confirmPhotoLine) {
                confirmPhotoLine.style.display = pendingPayload.building_photo_token ? "block" : "none";
            }
            if (confirmTotalText) {
                const discount = appliedCoupon ? Number(appliedCoupon.discount_amount || 0) : 0;
                const payable = Math.max(currentRawTotal - discount, 0) + currentTip;
                confirmTotalText.textContent = `₹${payable.toFixed(2)}`;
            }
            confirmModal.style.display = "flex";
        } else {
            executeOrderSubmission(pendingPayload);
        }
    });

    if (confirmEditBtn && confirmModal) {
        confirmEditBtn.addEventListener("click", () => {
            confirmModal.style.display = "none";
        });
    }

    if (confirmSubmitBtn) {
        confirmSubmitBtn.addEventListener("click", () => {
            if (!pendingPayload) return;
            executeOrderSubmission(pendingPayload);
        });
    }

    const checkoutGpsBtn = document.getElementById("checkout-gps-pin-btn");
    const checkoutOpenLocBtn = document.getElementById("checkout-open-loc-btn");
    const checkoutGpsStatus = document.getElementById("checkout-gps-status");
    const savedBox = document.getElementById("checkout-saved-addresses");
    const savedList = document.getElementById("checkout-saved-addresses-list");

    function fillCheckoutAddress(a) {
        if (!a) return;
        resetIdempotencyKey();
        const resolvedId = a.id || a.address_id || "";
        const isSavedAddr = Boolean(resolvedId);
        const setVal = (id, v, overwriteNonEmpty = true) => {
            const el = document.getElementById(id);
            if (!el || v === undefined || v === null) return;
            if (!overwriteNonEmpty && String(el.value || "").trim() !== "") return;
            el.value = String(v);
        };
        setVal("saved_address_id", resolvedId, true);
        if (isSavedAddr || a.label || a.address_label) {
            setAddressType(a.label || a.address_label || "House");
        }
        if (a.full_name) setVal("full_name", a.full_name, isSavedAddr);
        if (a.phone) setVal("phone", a.phone, isSavedAddr);
        if (a.house_flat_number !== undefined) setVal("house_flat_number", a.house_flat_number, isSavedAddr);
        if (a.floor_number !== undefined) setVal("floor_number", a.floor_number, isSavedAddr);
        if (a.building_street !== undefined) setVal("building_street", a.building_street, isSavedAddr);
        if (a.area_locality !== undefined) setVal("area_locality", a.area_locality, isSavedAddr);
        if (a.delivery_instructions !== undefined) setVal("delivery_instructions", a.delivery_instructions, isSavedAddr);
        if (a.address_line) {
            const addrEl = document.getElementById("address");
            if (addrEl && (isSavedAddr || !String(addrEl.value || "").trim())) {
                let addrText = String(a.address_line).trim();
                const lm = String(a.landmark || "").trim();
                if (lm && !addrText.toLowerCase().includes(lm.toLowerCase())) {
                    addrText = `${addrText}, ${lm.toLowerCase().startsWith("near ") ? lm : `Near ${lm}`}`;
                }
                addrEl.value = addrText;
                addressAutoSynced = false;
            }
        }
        if (a.city) setVal("city", a.city, isSavedAddr);
        if (a.state) setVal("state", a.state, isSavedAddr);
        if (a.pincode) setVal("pincode", a.pincode, isSavedAddr);
        setVal("delivery_latitude", a.latitude || "", true);
        setVal("delivery_longitude", a.longitude || "", true);
        if (a.latitude && a.longitude) {
            showMessage("");
            if (checkoutGpsStatus) {
                checkoutGpsStatus.textContent = `Pinned coordinates attached: ${a.latitude}, ${a.longitude}`;
            }
        } else if (checkoutGpsStatus) {
            checkoutGpsStatus.textContent = "No delivery pin attached yet. Capture GPS or choose a Kanpur area above (your manual address fields remain editable).";
        }
    }

    if (checkoutOpenLocBtn) {
        checkoutOpenLocBtn.addEventListener("click", () => {
            const navLocBtn = document.getElementById("nav-location-btn");
            if (navLocBtn) {
                navLocBtn.click();
            } else {
                showMessage("Use the header 'Deliver to' selector or Capture Current GPS Pin to verify your 10 km Kanpur location.");
            }
        });
    }

    if (checkoutGpsBtn) {
        checkoutGpsBtn.addEventListener("click", () => {
            if (!navigator.geolocation) {
                if (checkoutGpsStatus) checkoutGpsStatus.textContent = "Geolocation is not supported in this browser. Click 'Choose Kanpur Area / Pin' above to select your Kanpur locality without GPS.";
                return;
            }
            if (checkoutGpsStatus) checkoutGpsStatus.textContent = "Requesting browser location permission...";
            navigator.geolocation.getCurrentPosition(
                (pos) => {
                    const lat = pos.coords.latitude.toFixed(6);
                    const lng = pos.coords.longitude.toFixed(6);
                    const latEl = document.getElementById("delivery_latitude");
                    const lngEl = document.getElementById("delivery_longitude");
                    if (latEl) latEl.value = lat;
                    if (lngEl) lngEl.value = lng;
                    showMessage("");
                    if (checkoutGpsStatus) checkoutGpsStatus.textContent = `GPS coordinates attached (${lat}, ${lng}). Manual address fields kept unchanged.`;
                },
                () => {
                    if (checkoutGpsStatus) checkoutGpsStatus.textContent = "Location permission declined or unavailable. Your manual address is kept — click 'Choose Kanpur Area / Pin' above to verify 10 km Kanpur delivery without GPS.";
                },
                { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 }
            );
        });
    }

    if (savedBox && savedList && window.TIPSYCART_IS_AUTHENTICATED) {
        fetch("/api/customer/addresses/", { credentials: "same-origin" })
            .then(r => r.ok ? r.json() : null)
            .then(data => {
                const addrs = data && Array.isArray(data.addresses) ? data.addresses : [];
                if (!addrs.length) return;
                savedBox.style.display = "block";
                savedList.replaceChildren();
                addrs.forEach(a => {
                    const chip = document.createElement("button");
                    chip.type = "button";
                    chip.className = "tc-checkout-addr-chip";
                    chip.dataset.addrId = String(a.id);
                    const strong = document.createElement("strong");
                    strong.textContent = a.label || "Saved";
                    chip.appendChild(strong);
                    chip.appendChild(document.createTextNode(`: ${a.address_line}, ${a.pincode}`));
                    savedList.appendChild(chip);
                });
                savedList.addEventListener("click", (e) => {
                    const btn = e.target.closest(".tc-checkout-addr-chip");
                    if (!btn) return;
                    const chosen = addrs.find(item => String(item.id) === String(btn.dataset.addrId));
                    fillCheckoutAddress(chosen);
                });
            })
            .catch(() => {});
    }

    window.addEventListener("tipsy:locationUpdated", (e) => {
        if (e && e.detail) fillCheckoutAddress(e.detail);
    });

    loadCart();
});
