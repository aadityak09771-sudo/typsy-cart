

document.addEventListener("DOMContentLoaded", () => {
    const currentPath = window.location.pathname.replace(/\/+$/, "") || "/";

    document.querySelectorAll(".site-nav a").forEach(link => {
        const linkPath = link.pathname.replace(/\/+$/, "") || "/";

        if (linkPath === currentPath) {
            link.setAttribute("aria-current", "page");
        }
    });

    // ========================================================
    // GLOBAL FLIPKART / AMAZON STYLE CART DRAWER & CONTROLLER
    // ========================================================
    const CART_STORAGE_KEY = "tipsy_cart_website_guest_v1";

    const overlay = document.getElementById("side-cart-overlay");
    const drawer = document.getElementById("side-cart-drawer");
    const closeBtn = document.getElementById("close-drawer-btn");
    const floatingBtn = document.getElementById("floating-side-cart");
    const navCartBtn = document.getElementById("nav-cart-btn");
    const mobileBottomCartBtn = document.getElementById("mobile-bottom-cart-btn");
    const navBadge = document.getElementById("nav-cart-badge");
    const sideBadge = document.getElementById("side-cart-badge");
    const mobileBottomBadge = document.getElementById("mobile-bottom-cart-badge");
    const drawerCount = document.getElementById("drawer-items-count");
    const itemsContainer = document.getElementById("drawer-items-container");
    const drawerFooter = document.getElementById("drawer-footer");
    const drawerSubtotal = document.getElementById("drawer-items-subtotal");
    const drawerTotal = document.getElementById("drawer-total-amount");
    const clearBtn = document.getElementById("drawer-clear-btn");
    const continueBtn = document.getElementById("drawer-continue-btn");
    const toast = document.getElementById("cart-floating-toast");
    const toastText = document.getElementById("cart-toast-text");
    const toastViewBtn = document.getElementById("cart-toast-view-btn");

    let toastTimer = null;

    function getCookie(name) {
        let cookieValue = null;
        if (document.cookie && document.cookie !== "") {
            const cookies = document.cookie.split(";");
            for (let i = 0; i < cookies.length; i++) {
                const cookie = cookies[i].trim();
                if (cookie.substring(0, name.length + 1) === (name + "=")) {
                    cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                    break;
                }
            }
        }
        return cookieValue;
    }

    function getLocalCart() {
        try {
            const saved = JSON.parse(localStorage.getItem(CART_STORAGE_KEY) || "[]");
            return Array.isArray(saved) ? saved : [];
        } catch {
            return [];
        }
    }

    function saveLocalCart(cart) {
        try {
            localStorage.setItem(CART_STORAGE_KEY, JSON.stringify(cart));
        } catch (e) {
            console.warn("Could not save cart:", e);
        }
        updateGlobalCartBadges(cart);
        try {
            window.dispatchEvent(new CustomEvent("tipsy:cartUpdated", { detail: { cart } }));
        } catch (e) {}
    }

    function getCartItemQty(productId, variantId = null) {
        const cart = getLocalCart();
        const pId = Number(productId);
        const vId = variantId ? Number(variantId) : null;
        const item = cart.find(x => Number(x.id) === pId && ((x.variant_id ? Number(x.variant_id) : null) === vId));
        return item ? (Number(item.quantity) || 0) : 0;
    }

    function changeCartQtyGlobal(productId, delta, variantId = null, itemData = {}) {
        let cart = getLocalCart();
        const pId = Number(productId);
        const vId = variantId ? Number(variantId) : null;
        let item = cart.find(x => Number(x.id) === pId && ((x.variant_id ? Number(x.variant_id) : null) === vId));
        let newQty = 0;

        if (delta > 0) {
            if (item) {
                item.quantity = Math.min(100, (Number(item.quantity) || 0) + delta);
                newQty = item.quantity;
                if ((!item.price || Number(item.price) === 0) && itemData && itemData.price && Number(itemData.price) > 0) {
                    item.price = Number(itemData.price);
                }
                if ((!item.image_url || item.image_url === "") && itemData && itemData.image_url) {
                    item.image_url = itemData.image_url;
                }
                if ((!item.variant_title || item.variant_title === "") && itemData && itemData.variant_title) {
                    item.variant_title = itemData.variant_title;
                }
            } else {
                newQty = Math.min(100, delta);
                item = {
                    id: pId,
                    name: String(itemData.name || "Product"),
                    price: Number(itemData.price || 0),
                    image_url: itemData.image_url || "",
                    quantity: newQty,
                    variant_id: vId,
                    variant_title: itemData.variant_title || ""
                };
                cart.push(item);
            }
            syncBackendCartAdd(pId, delta, vId);
            showCartToast(item.variant_title ? `${item.name} (${item.variant_title})` : item.name);
        } else if (delta < 0) {
            if (item) {
                const dec = Math.abs(delta);
                if (item.quantity > dec) {
                    item.quantity -= dec;
                    newQty = item.quantity;
                } else {
                    cart = cart.filter(x => !(Number(x.id) === pId && ((x.variant_id ? Number(x.variant_id) : null) === vId)));
                    newQty = 0;
                }
                syncBackendCartRemove(pId, vId);
            }
        }

        saveLocalCart(cart);
        renderCartDrawer();
        return newQty;
    }

    function calculateTotalCount(cart) {
        return cart.reduce((sum, item) => sum + (Number(item.quantity) || 0), 0);
    }

    function calculateTotalAmount(cart) {
        return cart.reduce((sum, item) => sum + ((Number(item.price) || 0) * (Number(item.quantity) || 0)), 0);
    }

    function updateGlobalCartBadges(cartParam) {
        const cart = cartParam || getLocalCart();
        const count = calculateTotalCount(cart);

        if (navBadge) navBadge.textContent = count;
        if (mobileBottomBadge) mobileBottomBadge.textContent = count;
        if (sideBadge) {
            sideBadge.textContent = count;
            sideBadge.classList.add("bump");
            setTimeout(() => sideBadge.classList.remove("bump"), 300);
        }
        if (drawerCount) drawerCount.textContent = count;
    }

    let lastCartSoundAt = 0;

    if (toastViewBtn) {
        toastViewBtn.addEventListener("click", () => {
            clearTimeout(toastTimer);
            if (toast) toast.classList.remove("show");
            openCartDrawer();
        });
    }

    function showCartToast(itemName) {
        if (!toast) return;
        if (toastText) {
            toastText.textContent = itemName
                ? `Added to cart: ${itemName}`
                : `Product added to cart successfully!`;
        }
        toast.classList.add("show");
        const now = Date.now();
        if (window.TipsyCartSound && now - lastCartSoundAt > 250) {
            lastCartSoundAt = now;
            window.TipsyCartSound.play("cart_add");
        }
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => {
            toast.classList.remove("show");
        }, 2500);
    }

    async function syncBackendCartAdd(productId, quantity, variantId) {
        try {
            await fetch("/orders/cart/add/", {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": getCookie("csrftoken") || ""
                },
                body: JSON.stringify({
                    product_id: productId,
                    quantity: quantity || 1,
                    variant_id: variantId || null
                })
            });
        } catch (e) {
            // Quiet ignore for guest users
        }
    }

    async function syncBackendCartRemove(productId, variantId) {
        try {
            await fetch("/orders/cart/remove/", {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": getCookie("csrftoken") || ""
                },
                body: JSON.stringify({
                    product_id: productId,
                    variant_id: variantId || null
                })
            });
        } catch (e) {
            // Quiet ignore
        }
    }

    async function syncBackendCartClear() {
        try {
            await fetch("/orders/cart/clear/", {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": getCookie("csrftoken") || ""
                }
            });
        } catch (e) {
            // Quiet ignore
        }
    }

    function renderCartDrawer() {
        const cart = getLocalCart();
        updateGlobalCartBadges(cart);

        if (!itemsContainer) return;

        if (cart.length === 0) {
            itemsContainer.innerHTML = `
                <div class="drawer-empty-state">
                    <div class="empty-icon">🛍️</div>
                    <h4>Your Cart is Empty</h4>
                    <p>Looks like you haven't added anything to your cart yet.</p>
                    <a href="/shop/" class="drawer-checkout-btn" style="display:inline-block; max-width:200px; padding:10px 18px; font-size:13px;">
                        Explore Shop →
                    </a>
                </div>
            `;
            if (drawerFooter) drawerFooter.style.display = "none";
            return;
        }

        if (drawerFooter) drawerFooter.style.display = "block";

        const totalAmount = calculateTotalAmount(cart);
        if (drawerSubtotal) drawerSubtotal.textContent = `₹${totalAmount.toFixed(2)}`;
        if (drawerTotal) drawerTotal.textContent = `₹${totalAmount.toFixed(2)}`;

        itemsContainer.innerHTML = cart.map(item => {
            const price = Number(item.price) || 0;
            const qty = Number(item.quantity) || 1;
            const subtotal = (price * qty).toFixed(2);
            const imgHtml = item.image_url
                ? `<img src="${item.image_url}" alt="${item.name}" onerror="this.outerHTML='<span class=\\'drawer-item-thumb\\'>🛍️</span>'">`
                : `🛍️`;
            const vIdAttr = item.variant_id ? `data-variant-id="${item.variant_id}"` : "";

            return `
                <div class="drawer-item-card" data-product-id="${item.id}" ${vIdAttr}>
                    <div class="drawer-item-thumb">${imgHtml}</div>
                    <div class="drawer-item-meta">
                        <strong>${item.name}</strong>
                        ${item.variant_title ? `<span style="display:block; font-size:12px; color:#a51655; font-weight:600; margin:1px 0;">Option: ${item.variant_title}</span>` : ""}
                        <span class="tc-stock-badge ${item.in_stock === false ? "out-of-stock" : "in-stock"}" style="margin:2px 0;">${item.in_stock === false ? "OUT OF STOCK" : "IN STOCK"}</span>
                        <span class="drawer-item-price">₹${price.toFixed(2)} each</span>
                        <div class="drawer-qty-stepper">
                            <button type="button" class="btn-qty-minus" data-id="${item.id}" ${vIdAttr} aria-label="Decrease quantity">−</button>
                            <span>${qty}</span>
                            <button type="button" class="btn-qty-plus" data-id="${item.id}" ${vIdAttr} aria-label="Increase quantity">+</button>
                        </div>
                    </div>
                    <div class="drawer-item-actions">
                        <span class="drawer-item-subtotal">₹${subtotal}</span>
                        <button type="button" class="drawer-remove-btn" data-id="${item.id}" ${vIdAttr} title="Remove item">🗑️</button>
                    </div>
                </div>
            `;
        }).join("");
    }

    function openCartDrawer() {
        renderCartDrawer();
        if (drawer) drawer.classList.add("open");
        if (overlay) overlay.classList.add("open");
        document.body.style.overflow = "hidden"; // Prevent body scrolling while viewing cart
    }

    function closeCartDrawer() {
        if (drawer) drawer.classList.remove("open");
        if (overlay) overlay.classList.remove("open");
        document.body.style.overflow = "";
    }

    // Event Listeners for drawer controls
    if (floatingBtn) floatingBtn.addEventListener("click", openCartDrawer);
    if (navCartBtn) navCartBtn.addEventListener("click", openCartDrawer);
    if (mobileBottomCartBtn) mobileBottomCartBtn.addEventListener("click", openCartDrawer);
    if (closeBtn) closeBtn.addEventListener("click", closeCartDrawer);
    if (overlay) overlay.addEventListener("click", closeCartDrawer);
    if (continueBtn) continueBtn.addEventListener("click", closeCartDrawer);

    if (clearBtn) {
        clearBtn.addEventListener("click", () => {
            if (confirm("Are you sure you want to clear your cart?")) {
                saveLocalCart([]);
                syncBackendCartClear();
                renderCartDrawer();
            }
        });
    }

    // Helper to match cart item by product ID and variant ID
    const matchCartItem = (item, id, vId) => {
        if (Number(item.id) !== Number(id)) return false;
        const itemVId = item.variant_id ? Number(item.variant_id) : null;
        const targetVId = vId ? Number(vId) : null;
        return itemVId === targetVId;
    };

    // Delegated actions inside itemsContainer (stepper +/- and delete)
    if (itemsContainer) {
        itemsContainer.addEventListener("click", event => {
            const plusBtn = event.target.closest(".btn-qty-plus");
            const minusBtn = event.target.closest(".btn-qty-minus");
            const removeBtn = event.target.closest(".drawer-remove-btn");

            if (plusBtn) {
                const id = Number(plusBtn.dataset.id);
                const vId = plusBtn.dataset.variantId ? Number(plusBtn.dataset.variantId) : null;
                let cart = getLocalCart();
                const item = cart.find(x => matchCartItem(x, id, vId));
                if (item) {
                    item.quantity += 1;
                    saveLocalCart(cart);
                    syncBackendCartAdd(id, 1, vId);
                    renderCartDrawer();
                }
            } else if (minusBtn) {
                const id = Number(minusBtn.dataset.id);
                const vId = minusBtn.dataset.variantId ? Number(minusBtn.dataset.variantId) : null;
                let cart = getLocalCart();
                const item = cart.find(x => matchCartItem(x, id, vId));
                if (item) {
                    if (item.quantity > 1) {
                        item.quantity -= 1;
                    } else {
                        cart = cart.filter(x => !matchCartItem(x, id, vId));
                    }
                    saveLocalCart(cart);
                    syncBackendCartRemove(id, vId);
                    renderCartDrawer();
                }
            } else if (removeBtn) {
                const id = Number(removeBtn.dataset.id);
                const vId = removeBtn.dataset.variantId ? Number(removeBtn.dataset.variantId) : null;
                let cart = getLocalCart().filter(x => !matchCartItem(x, id, vId));
                saveLocalCart(cart);
                syncBackendCartRemove(id, vId);
                renderCartDrawer();
            }
        });
    }

    // Initial badge update on page load
    updateGlobalCartBadges();

    // ========================================================
    // FOOTER NEWSLETTER SUBSCRIPTION HANDLER
    // ========================================================
    const newsletterForm = document.getElementById("tc-newsletter-form");
    const newsletterEmail = document.getElementById("tc-newsletter-email");
    const newsletterMsg = document.getElementById("tc-newsletter-msg");
    const newsletterBtn = document.getElementById("tc-newsletter-btn");

    if (newsletterForm && newsletterEmail && newsletterMsg) {
        newsletterForm.addEventListener("submit", async (e) => {
            e.preventDefault();
            const email = newsletterEmail.value.trim();
            const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

            if (!email || !emailRegex.test(email)) {
                newsletterMsg.textContent = "Please enter a valid email address.";
                newsletterMsg.className = "tc-newsletter-msg error";
                newsletterEmail.focus();
                return;
            }

            const csrfTokenInput = newsletterForm.querySelector('input[name="csrfmiddlewaretoken"]');
            const csrfToken = csrfTokenInput ? csrfTokenInput.value : "";

            if (newsletterBtn) {
                newsletterBtn.disabled = true;
                newsletterBtn.textContent = "Subscribing...";
            }
            newsletterMsg.textContent = "";

            try {
                const response = await fetch("/newsletter/subscribe/", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        "X-CSRFToken": csrfToken
                    },
                    body: JSON.stringify({ email })
                });

                const data = await response.json();

                if (response.ok && data.success) {
                    newsletterMsg.textContent = data.message || "Thank you for subscribing!";
                    newsletterMsg.className = "tc-newsletter-msg success";
                    newsletterEmail.value = "";
                } else {
                    newsletterMsg.textContent = data.message || "Subscription failed. Please check the email and try again.";
                    newsletterMsg.className = "tc-newsletter-msg error";
                }
            } catch (err) {
                newsletterMsg.textContent = "Connection error. Please try again.";
                newsletterMsg.className = "tc-newsletter-msg error";
            } finally {
                if (newsletterBtn) {
                    newsletterBtn.disabled = false;
                    newsletterBtn.textContent = "Subscribe";
                }
            }
        });
    }

    // ========================================================
    // APP STORE BADGES COMING SOON TOAST
    // ========================================================
    document.querySelectorAll(".tc-app-badge").forEach(badge => {
        badge.addEventListener("click", (e) => {
            e.preventDefault();
            const store = badge.getAttribute("data-store") || "App Store";
            if (typeof showCartToast === "function") {
                showCartToast(`TipsyCart on ${store} is launching soon in Kanpur! 🚀`);
            } else {
                alert(`TipsyCart on ${store} is launching soon for Kanpur! Stay tuned for fast deliveries.`);
            }
        });
    });

    // -------------------------------------------------------------------------
    // NAVBAR SEARCH & REAL-TIME AUTOCOMPLETE (BLINKIT STYLE)
    // -------------------------------------------------------------------------
    function escapeHtml(str) {
        return String(str ?? "").replace(/[&<>"']/g, char => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[char]);
    }

    const navSearchInput = document.getElementById("navbar-search-input");
    const navSearchClearBtn = document.getElementById("nav-search-clear-btn");
    const navSearchDropdown = document.getElementById("navbar-search-dropdown");
    const navSearchLoading = document.getElementById("nav-search-loading");
    const navSearchResultsList = document.getElementById("nav-search-results-list");
    const navSearchEmpty = document.getElementById("nav-search-empty");
    const navSearchEmptyQuery = document.getElementById("nav-search-empty-query");
    const navSearchFooter = document.getElementById("nav-search-footer");
    const navSearchViewAll = document.getElementById("nav-search-view-all");
    const navSearchViewAllQuery = document.getElementById("nav-search-view-all-query");

    if (navSearchInput && navSearchDropdown) {
        let debounceTimer = null;
        let currentQuery = "";
        let activeIndex = -1;

        function closeSearchDropdown() {
            navSearchDropdown.style.display = "none";
            activeIndex = -1;
        }

        function openSearchDropdown() {
            navSearchDropdown.style.display = "flex";
        }

        function updateClearButton() {
            if (navSearchClearBtn) {
                navSearchClearBtn.style.display = navSearchInput.value.trim().length > 0 ? "inline-flex" : "none";
            }
        }

        if (navSearchClearBtn) {
            navSearchClearBtn.addEventListener("click", () => {
                navSearchInput.value = "";
                updateClearButton();
                closeSearchDropdown();
                navSearchInput.focus();
            });
        }

        async function fetchSearchResults(query) {
            currentQuery = query;
            if (navSearchLoading) navSearchLoading.style.display = "flex";
            if (navSearchEmpty) navSearchEmpty.style.display = "none";
            if (navSearchResultsList) navSearchResultsList.innerHTML = "";
            if (navSearchFooter) navSearchFooter.style.display = "none";
            openSearchDropdown();

            try {
                const response = await fetch(`/api/search/?q=${encodeURIComponent(query)}`);
                if (!response.ok) throw new Error("Search request failed");
                const data = await response.json();

                if (query !== currentQuery) return;

                if (navSearchLoading) navSearchLoading.style.display = "none";
                const results = data.results || [];

                if (results.length === 0) {
                    if (navSearchEmptyQuery) navSearchEmptyQuery.textContent = query;
                    if (navSearchEmpty) navSearchEmpty.style.display = "block";
                    return;
                }

                if (navSearchResultsList) {
                    const didYouMeanHtml = data.did_you_mean
                        ? `<div style="padding: 7px 14px; font-size: 12px; color: #475569; background: #fff0f6; border-bottom: 1px solid #fce7f3; display: flex; align-items: center; gap: 6px;"><span>💡</span><span>Showing results for <strong style="color: #a51655;">${escapeHtml(data.did_you_mean)}</strong></span></div>`
                        : '';

                    navSearchResultsList.innerHTML = didYouMeanHtml + results.map((item, idx) => {
                        const priceHtml = item.is_variable && item.price_range_display
                            ? `<span class="nav-search-price">${escapeHtml(item.price_range_display)}</span>`
                            : `<span class="nav-search-price">₹${escapeHtml(item.price)}</span>`;
                        const mrpHtml = item.discount_percentage > 0
                            ? `<span class="nav-search-mrp">₹${escapeHtml(item.original_price)}</span>`
                            : '';
                        const discountHtml = item.discount_percentage > 0
                            ? `<span class="nav-search-badge" style="background: #fdf2f8; color: #a51655;">${item.discount_percentage}% OFF</span>`
                            : '';
                        const categoryHtml = item.category
                            ? `<span class="nav-search-badge">${escapeHtml(item.category)}</span>`
                            : '';
                        const colourHtml = item.matched_colour_name
                            ? `<span class="nav-search-badge" style="background: #fff0f5; color: #a51655; border: 1px solid #fbcfe8; font-weight: 700;">💄 Shade: ${escapeHtml(item.matched_colour_name)}</span>`
                            : '';

                        return `
                            <a href="${escapeHtml(item.url)}" class="nav-search-item" data-index="${idx}" role="option">
                                <img src="${escapeHtml(item.image_url)}" alt="${escapeHtml(item.name)}" class="nav-search-thumb" loading="lazy">
                                <div class="nav-search-info">
                                    <div class="nav-search-title">${escapeHtml(item.name)}</div>
                                    <div class="nav-search-meta">
                                        ${item.brand ? `<span>${escapeHtml(item.brand)}</span> • ` : ''}
                                        ${categoryHtml}
                                        ${colourHtml}
                                        ${discountHtml}
                                    </div>
                                </div>
                                <div class="nav-search-price-wrap">
                                    ${priceHtml}
                                    ${mrpHtml}
                                </div>
                            </a>
                        `;
                    }).join("");
                }

                if (navSearchFooter && navSearchViewAll && navSearchViewAllQuery) {
                    navSearchViewAllQuery.textContent = query;
                    navSearchViewAll.href = `/search/?q=${encodeURIComponent(query)}`;
                    navSearchFooter.style.display = "block";
                }

            } catch (err) {
                console.warn("TipsyCart Navbar Search error:", err);
                if (navSearchLoading) navSearchLoading.style.display = "none";
            }
        }

        // Rotating multilingual/local search placeholder hints (never modifies input value)
        const placeholderExamples = [
            "Search for 'Fresh Onion / प्याज'...",
            "Search for 'Potato / आलू / Aloo'...",
            "Search for 'Tomato / टमाटर'...",
            "Search for 'Milk / दूध / Dudh'...",
            "Search for 'Rice / चावल / Chawal'..."
        ];
        let phIdx = 0;
        if (!navSearchInput.value) {
            setInterval(() => {
                if (document.activeElement !== navSearchInput && !navSearchInput.value) {
                    phIdx = (phIdx + 1) % placeholderExamples.length;
                    navSearchInput.setAttribute("placeholder", placeholderExamples[phIdx]);
                }
            }, 3400);
        }

        navSearchInput.addEventListener("input", (e) => {
            const query = e.target.value.trim();
            updateClearButton();
            clearTimeout(debounceTimer);

            if (query.length < 2) {
                closeSearchDropdown();
                return;
            }

            debounceTimer = setTimeout(() => {
                fetchSearchResults(query);
            }, 280);
        });

        navSearchInput.addEventListener("focus", () => {
            const query = navSearchInput.value.trim();
            if (query.length >= 1 && navSearchResultsList && navSearchResultsList.children.length > 0) {
                openSearchDropdown();
            }
        });

        // Keyboard navigation (Arrow down, Arrow up, Escape, Enter)
        navSearchInput.addEventListener("keydown", (e) => {
            if (!navSearchResultsList) return;
            const items = navSearchResultsList.querySelectorAll(".nav-search-item");
            if (e.key === "ArrowDown") {
                e.preventDefault();
                if (items.length > 0) {
                    activeIndex = (activeIndex + 1) % items.length;
                    highlightItem(items);
                }
            } else if (e.key === "ArrowUp") {
                e.preventDefault();
                if (items.length > 0) {
                    activeIndex = (activeIndex - 1 + items.length) % items.length;
                    highlightItem(items);
                }
            } else if (e.key === "Escape") {
                closeSearchDropdown();
            } else if (e.key === "Enter") {
                if (activeIndex >= 0 && items[activeIndex]) {
                    e.preventDefault();
                    items[activeIndex].click();
                }
            }
        });

        function highlightItem(items) {
            items.forEach((el, i) => {
                if (i === activeIndex) {
                    el.classList.add("highlighted");
                    el.scrollIntoView({ block: "nearest" });
                } else {
                    el.classList.remove("highlighted");
                }
            });
        }

        // Close on click outside
        document.addEventListener("click", (e) => {
            if (navSearchDropdown && navSearchInput && !navSearchDropdown.contains(e.target) && !navSearchInput.contains(e.target)) {
                closeSearchDropdown();
            }
        });

        updateClearButton();
    }

    // Unified global add-to-cart handler supporting simple & variable products
    window.addToCartGlobal = function(productId, name, price, imageUrl, quantity = 1, variantId = null, variantTitle = "") {
        let cart = getLocalCart();
        const pId = Number(productId);
        const vId = variantId ? Number(variantId) : null;
        const match = cart.find(x => Number(x.id) === pId && ((x.variant_id ? Number(x.variant_id) : null) === vId));
        if (match) {
            match.quantity += (quantity || 1);
            if (price) match.price = Number(price);
            if (imageUrl) match.image_url = imageUrl;
        } else {
            cart.push({
                id: pId,
                name: String(name),
                price: Number(price),
                image_url: imageUrl || "",
                quantity: quantity || 1,
                variant_id: vId,
                variant_title: variantTitle || ""
            });
        }
        saveLocalCart(cart);
        syncBackendCartAdd(pId, quantity || 1, vId);
        showCartToast(variantTitle ? `${name} (${variantTitle})` : `${name}`);
        renderCartDrawer();
    };

    // Export helpers globally so shop.js and script.js can call them
    window.updateGlobalCart = updateGlobalCartBadges;
    window.showCartToast = showCartToast;
    window.openCartDrawer = openCartDrawer;
    window.closeCartDrawer = closeCartDrawer;
    window.syncBackendCartAdd = syncBackendCartAdd;
    window.syncBackendCartRemove = syncBackendCartRemove;
    window.getLocalCart = getLocalCart;
    window.saveLocalCart = saveLocalCart;
    window.getCartItemQty = getCartItemQty;
    window.changeCartQtyGlobal = changeCartQtyGlobal;

    // ========================================================
    // GLOBAL PRODUCT CARD SLIDER & DIRECT CART STEPPER CONTROLLER
    // ========================================================

    function navigateSlider(slider, directionOrIndex) {
        if (!slider) return;
        let images = [];
        try {
            images = JSON.parse(slider.dataset.images || "[]");
        } catch {
            images = [];
        }
        if (!Array.isArray(images) || images.length <= 1) return;

        let currentIndex = parseInt(slider.dataset.currentIndex || "0", 10);
        if (isNaN(currentIndex)) currentIndex = 0;

        let newIndex = currentIndex;
        if (typeof directionOrIndex === "number") {
            newIndex = directionOrIndex;
        } else if (directionOrIndex === "next") {
            newIndex = (currentIndex + 1) % images.length;
        } else if (directionOrIndex === "prev") {
            newIndex = (currentIndex - 1 + images.length) % images.length;
        }

        slider.dataset.currentIndex = newIndex;

        const imgEl = slider.querySelector(".tc-slider-img");
        if (imgEl && images[newIndex]) {
            imgEl.src = images[newIndex];
        }

        const dots = slider.querySelectorAll(".tc-slider-dot");
        dots.forEach((dot, idx) => {
            if (idx === newIndex) {
                dot.classList.add("active");
            } else {
                dot.classList.remove("active");
            }
        });
    }

    function syncCardStepper(card) {
        if (!card) return;
        const productId = card.dataset.cardProductId || card.dataset.id;
        if (!productId) return;

        const variantId = card.dataset.selectedVariantId ? parseInt(card.dataset.selectedVariantId, 10) : null;
        const qty = getCartItemQty(productId, variantId);
        let actionWrap = card.querySelector(".tc-card-action-wrap");
        if (!actionWrap) {
            const addBtn = card.querySelector(".tc-card-add-btn, .tc-card-stepper");
            if (addBtn && addBtn.parentNode) {
                actionWrap = document.createElement("div");
                actionWrap.className = "tc-card-action-wrap";
                addBtn.parentNode.insertBefore(actionWrap, addBtn);
                actionWrap.appendChild(addBtn);
            } else {
                return;
            }
        }

        const isOutOfStock = card.dataset.isOutOfStock === "true";

        if (qty > 0) {
            actionWrap.innerHTML = `
                <div class="tc-card-stepper" data-product-id="${productId}">
                    <button type="button" class="tc-stepper-btn tc-stepper-dec" aria-label="Decrease quantity">−</button>
                    <span class="tc-stepper-qty">${qty}</span>
                    <button type="button" class="tc-stepper-btn tc-stepper-inc" aria-label="Increase quantity">+</button>
                </div>
            `;
        } else {
            if (isOutOfStock) {
                actionWrap.innerHTML = `
                    <button type="button" class="tc-card-add-btn disabled" disabled>
                        Out of Stock
                    </button>
                `;
            } else {
                actionWrap.innerHTML = `
                    <button type="button" class="tc-card-add-btn">
                        Add to Cart 🛒
                    </button>
                `;
            }
        }
    }

    function syncAllCardSteppers(container = document) {
        const cards = container.querySelectorAll("[data-card-product-id]");
        cards.forEach(card => syncCardStepper(card));
    }

    // Touch swipe handling for sliders
    let touchStartX = 0;
    let touchStartY = 0;
    let touchSliderTarget = null;

    document.addEventListener("touchstart", (e) => {
        const slider = e.target.closest(".tc-card-slider");
        if (slider) {
            touchSliderTarget = slider;
            touchStartX = e.touches[0].clientX;
            touchStartY = e.touches[0].clientY;
        } else {
            touchSliderTarget = null;
        }
    }, { passive: true });

    document.addEventListener("touchend", (e) => {
        if (!touchSliderTarget) return;
        const touchEndX = e.changedTouches[0].clientX;
        const touchEndY = e.changedTouches[0].clientY;
        const diffX = touchEndX - touchStartX;
        const diffY = touchEndY - touchStartY;

        if (Math.abs(diffX) > Math.abs(diffY) && Math.abs(diffX) > 35) {
            if (diffX < 0) {
                navigateSlider(touchSliderTarget, "next");
            } else {
                navigateSlider(touchSliderTarget, "prev");
            }
        }
        touchSliderTarget = null;
    }, { passive: true });

    // Delegated click handling on document for slider arrows, dots, chips, add-to-cart and steppers
    document.addEventListener("click", (e) => {
        // 1. Slider prev arrow
        const prevBtn = e.target.closest(".tc-slider-prev");
        if (prevBtn) {
            e.preventDefault();
            e.stopPropagation();
            const slider = prevBtn.closest(".tc-card-slider");
            navigateSlider(slider, "prev");
            return;
        }

        // 2. Slider next arrow
        const nextBtn = e.target.closest(".tc-slider-next");
        if (nextBtn) {
            e.preventDefault();
            e.stopPropagation();
            const slider = nextBtn.closest(".tc-card-slider");
            navigateSlider(slider, "next");
            return;
        }

        // 3. Slider dot
        const dot = e.target.closest(".tc-slider-dot");
        if (dot) {
            e.preventDefault();
            e.stopPropagation();
            const slider = dot.closest(".tc-card-slider");
            const idx = parseInt(dot.dataset.index, 10);
            if (!isNaN(idx)) {
                navigateSlider(slider, idx);
            }
            return;
        }

        // 4. Variant chip click
        const chip = e.target.closest(".tc-variant-chip");
        if (chip) {
            e.preventDefault();
            e.stopPropagation();
            const card = chip.closest("[data-card-product-id]");
            if (!card) return;

            const chips = card.querySelectorAll(".tc-variant-chip");
            chips.forEach(c => c.classList.remove("active"));
            chip.classList.add("active");

            const variantId = chip.dataset.variantId || "";
            card.dataset.selectedVariantId = variantId;

            if (chip.dataset.price) {
                card.dataset.selectedPrice = chip.dataset.price;
            }
            if (chip.dataset.origPrice) {
                card.dataset.selectedOrigPrice = chip.dataset.origPrice;
            }
            if (chip.dataset.title) {
                card.dataset.selectedVariantTitle = chip.dataset.title;
            }
            if (chip.dataset.image) {
                card.dataset.selectedImage = chip.dataset.image;
            }

            const priceEl = card.querySelector(".tc-current-price, .tc-price-current, .tc-card-curr-price");
            if (priceEl && chip.dataset.price) {
                priceEl.textContent = `₹${chip.dataset.price}`;
            }

            const origPriceEl = card.querySelector(".tc-original-price, .tc-price-original, .tc-card-orig-price");
            if (origPriceEl) {
                if (chip.dataset.origPrice && Number(chip.dataset.origPrice) > Number(chip.dataset.price)) {
                    origPriceEl.textContent = `₹${chip.dataset.origPrice}`;
                    origPriceEl.style.display = "";
                } else {
                    origPriceEl.style.display = "none";
                }
            }

            const discEl = card.querySelector(".tc-card-discount-badge, .tc-discount-badge");
            if (discEl) {
                const discPct = parseInt(chip.dataset.discount || "0", 10);
                if (discPct > 0) {
                    discEl.textContent = `${discPct}% OFF`;
                    discEl.style.display = "";
                } else {
                    discEl.style.display = "none";
                }
            }

            const stock = parseInt(chip.dataset.stock || "0", 10);
            card.dataset.isOutOfStock = stock <= 0 ? "true" : "false";

            if (chip.dataset.image) {
                const slider = card.querySelector(".tc-card-slider");
                if (slider) {
                    let images = [];
                try { images = JSON.parse(slider.dataset.images || "[]"); } catch {}
                    const imgIdx = images.indexOf(chip.dataset.image);
                    if (imgIdx >= 0) {
                        navigateSlider(slider, imgIdx);
                    } else {
                        const imgEl = slider.querySelector(".tc-slider-img");
                        if (imgEl) imgEl.src = chip.dataset.image;
                    }
                } else {
                    const imgEl = card.querySelector(".tc-card-img, .product-image");
                    if (imgEl) imgEl.src = chip.dataset.image;
                }
            }

            syncCardStepper(card);
            return;
        }

        // 5. Colour swatch dot click on product cards
        const swatchDot = e.target.closest(".tc-card-swatch-dot");
        if (swatchDot) {
            e.preventDefault();
            e.stopPropagation();
            const card = swatchDot.closest("[data-card-product-id]");
            if (!card) return;

            // Highlight active swatch dot in this card
            const allDots = card.querySelectorAll(".tc-card-swatch-dot");
            allDots.forEach(d => {
                d.classList.remove("active");
                d.style.borderColor = "rgba(0,0,0,0.2)";
                d.style.boxShadow = "none";
            });
            swatchDot.classList.add("active");
            swatchDot.style.borderColor = "#a51655";
            swatchDot.style.boxShadow = "0 0 0 2px rgba(165,22,85,0.3)";

            const colourName = swatchDot.dataset.colourName || "";
            const colourImg = swatchDot.dataset.img || "";
            const pId = card.dataset.cardProductId || card.dataset.id;

            // Preview image on the card
            if (colourImg) {
                const slider = card.querySelector(".tc-card-slider");
                if (slider) {
                    let images = [];
                try { images = JSON.parse(slider.dataset.images || "[]"); } catch {}
                    const imgIdx = images.indexOf(colourImg);
                    if (imgIdx >= 0) {
                        navigateSlider(slider, imgIdx);
                    } else {
                        const imgEl = slider.querySelector(".tc-slider-img");
                        if (imgEl) imgEl.src = colourImg;
                    }
                } else {
                    const imgEl = card.querySelector(".tc-card-img, .product-image");
                    if (imgEl) imgEl.src = colourImg;
                }
            }

            // Update product link(s) on the card to deep-link to this colour
            if (colourName && pId) {
                const deepUrl = `/product/${pId}/?colour=${encodeURIComponent(colourName)}`;
                const track = card.querySelector(".tc-slider-track");
                if (track) {
                    track.setAttribute("onclick", `if(window.saveShopNavState)window.saveShopNavState(); window.location.href='${deepUrl}';`);
                }
                const titleLink = card.querySelector("a.tc-card-name, a.tc-card-title, a.tc-card-link-title, h2 a, h3 a");
                if (titleLink) {
                    titleLink.href = deepUrl;
                }
            }
            return;
        }

        // Helper to extract complete product card data safely
        function extractCardProductData(card) {
            const pId = card.dataset.cardProductId || card.dataset.id;
            const vId = card.dataset.selectedVariantId || null;
            const name = card.dataset.productName || card.querySelector(".tc-card-title, .product-title, h3")?.textContent.trim() || "Product";

            // 1. Check card dataset first
            let price = card.dataset.selectedPrice;

            // 2. If not found or zero, check active variant chip
            if (!price || Number(price) <= 0) {
                const activeChip = card.querySelector(".tc-variant-chip.active");
                if (activeChip && activeChip.dataset.price) {
                    price = activeChip.dataset.price;
                }
            }

            // 3. Fallback to visible price element text
            if (!price || Number(price) <= 0) {
                const priceEl = card.querySelector(".tc-card-curr-price, .tc-current-price, .tc-price-current, .price, .tc-card-price-row span:first-child");
                if (priceEl && priceEl.textContent) {
                    const clean = priceEl.textContent.replace(/[^0-9.]/g, "").trim();
                    if (clean && Number(clean) > 0) {
                        price = clean;
                    }
                }
            }
            if (!price || isNaN(Number(price))) {
                price = "0";
            }

            // Image extraction
            let img = card.dataset.selectedImage || "";
            if (!img) {
                const imgEl = card.querySelector(".tc-card-img, .tc-slider-img, .product-image, img");
                if (imgEl && imgEl.src) img = imgEl.src;
            }

            // Variant title extraction
            const activeChip = card.querySelector(".tc-variant-chip.active");
            const vTitle = activeChip ? activeChip.textContent.trim() : (card.dataset.selectedVariantTitle || "");

            return { pId, vId, name, price, img, vTitle };
        }

        // 5. Add to Cart button on card
        const addBtn = e.target.closest(".tc-card-add-btn");
        if (addBtn && !addBtn.disabled && !addBtn.classList.contains("disabled")) {
            e.preventDefault();
            e.stopPropagation();
            const card = addBtn.closest("[data-card-product-id]");
            if (!card) return;

            const { pId, vId, name, price, img, vTitle } = extractCardProductData(card);

            changeCartQtyGlobal(pId, 1, vId, {
                name: name,
                price: price,
                image_url: img,
                variant_title: vTitle
            });
            syncCardStepper(card);
            return;
        }

        // 6. Stepper increment button
        const incBtn = e.target.closest(".tc-stepper-inc");
        if (incBtn) {
            e.preventDefault();
            e.stopPropagation();
            const card = incBtn.closest("[data-card-product-id]");
            if (!card) return;

            const { pId, vId, name, price, img, vTitle } = extractCardProductData(card);

            changeCartQtyGlobal(pId, 1, vId, {
                name: name,
                price: price,
                image_url: img,
                variant_title: vTitle
            });
            syncCardStepper(card);
            return;
        }

        // 7. Stepper decrement button
        const decBtn = e.target.closest(".tc-stepper-dec");
        if (decBtn) {
            e.preventDefault();
            e.stopPropagation();
            const card = decBtn.closest("[data-card-product-id]");
            if (!card) return;

            const pId = card.dataset.cardProductId;
            const vId = card.dataset.selectedVariantId || null;

            changeCartQtyGlobal(pId, -1, vId);
            syncCardStepper(card);
            return;
        }
    });

    // Hover over colour swatch dot on product cards previews that shade's image
    document.addEventListener("mouseover", e => {
        const swatchDot = e.target.closest(".tc-card-swatch-dot");
        if (swatchDot) {
            const card = swatchDot.closest("[data-card-product-id]");
            if (!card) return;
            const colourImg = swatchDot.dataset.img;
            if (colourImg) {
                const imgEl = card.querySelector(".tc-slider-img, .tc-card-img, .product-image");
                if (imgEl && imgEl.src !== colourImg) {
                    imgEl.src = colourImg;
                }
            }
        }
    });

    // Sync all steppers on load and on cart update event
    syncAllCardSteppers();
    window.addEventListener("tipsy:cartUpdated", () => {
        syncAllCardSteppers();
    });

    window.syncAllCardSteppers = syncAllCardSteppers;
    window.syncCardStepper = syncCardStepper;
    window.navigateSlider = navigateSlider;

    // ---------------------------------------------------------------------
    // CUSTOMER WISHLIST (HEARTS ON CARDS, DETAIL PAGE, WISHLIST PAGE & NAVBAR)
    // ---------------------------------------------------------------------
    function getCookieValue(name) {
        const cookieStr = document.cookie || "";
        const parts = cookieStr.split(";");
        for (let i = 0; i < parts.length; i++) {
            const pair = parts[i].trim();
            if (pair.startsWith(name + "=")) {
                return decodeURIComponent(pair.slice(name.length + 1));
            }
        }
        return "";
    }

    function getWishlistSet() {
        const raw = Array.isArray(window.TIPSYCART_WISHLIST_IDS) ? window.TIPSYCART_WISHLIST_IDS : [];
        return new Set(raw.map(v => String(v)));
    }

    function updateWishlistBadge(count) {
        const badge = document.getElementById("nav-wishlist-badge");
        if (badge && typeof count === "number") {
            badge.textContent = String(count);
        }
    }

    function syncWishlistButtons(container = document) {
        const wlSet = getWishlistSet();
        container.querySelectorAll(".tc-wishlist-btn[data-wishlist-product-id]").forEach(btn => {
            const pid = String(btn.dataset.wishlistProductId || "");
            const active = wlSet.has(pid);
            btn.classList.toggle("is-wishlisted", active);
            const heartSpan = btn.querySelector(".tc-wl-heart");
            const textSpan = btn.querySelector(".tc-wl-text");
            if (heartSpan) {
                heartSpan.textContent = active ? "♥" : "♡";
            } else {
                btn.textContent = active ? "♥" : "♡";
            }
            if (textSpan) {
                textSpan.textContent = active ? "Saved" : "Wishlist";
            }
        });
    }

    document.addEventListener("click", async (e) => {
        const wlBtn = e.target.closest(".tc-wishlist-btn");
        if (!wlBtn) return;

        e.preventDefault();
        e.stopPropagation();

        if (!window.TIPSYCART_IS_AUTHENTICATED) {
            const nextPath = encodeURIComponent(window.location.pathname + window.location.search);
            window.location.href = `/login/?next=${nextPath}`;
            return;
        }

        const pid = wlBtn.dataset.wishlistProductId;
        const itemId = wlBtn.dataset.wishlistItemId;
        const csrfToken = getCookieValue("csrftoken");

        try {
            let res;
            if (wlBtn.classList.contains("tc-wishlist-remove-btn") && itemId) {
                res = await fetch(`/api/customer/wishlist/${itemId}/`, {
                    method: "DELETE",
                    headers: { "X-CSRFToken": csrfToken },
                });
            } else {
                res = await fetch("/api/customer/wishlist/toggle/", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        "X-CSRFToken": csrfToken,
                    },
                    body: JSON.stringify({ product_id: Number(pid) }),
                });
            }

            if (res.status === 401 || res.status === 403) {
                const nextPath = encodeURIComponent(window.location.pathname + window.location.search);
                window.location.href = `/login/?next=${nextPath}`;
                return;
            }
            if (!res.ok) return;

            const data = await res.json();
            const wlSet = getWishlistSet();
            if (wlBtn.classList.contains("tc-wishlist-remove-btn")) {
                wlSet.delete(String(pid));
                const cardRow = wlBtn.closest("[data-wishlist-row]");
                if (cardRow) cardRow.remove();
            } else if (data.in_wishlist) {
                wlSet.add(String(pid));
            } else {
                wlSet.delete(String(pid));
            }
            window.TIPSYCART_WISHLIST_IDS = Array.from(wlSet).map(v => Number(v));
            syncWishlistButtons();
            if (typeof data.count === "number") {
                updateWishlistBadge(data.count);
            }
        } catch (err) {
            console.warn("TipsyCart wishlist request error:", err);
        }
    });

    syncWishlistButtons();
    window.syncWishlistButtons = syncWishlistButtons;

    // ---------------------------------------------------------------------
    // LOCATION SELECTOR MODAL (CONSENT-GATED GPS + EMBEDDED MAP + SAVED ADDRESSES)
    // ---------------------------------------------------------------------
    const locBtn = document.getElementById("nav-location-btn");
    const locModal = document.getElementById("tc-location-modal");
    const locCloseBtn = document.getElementById("tc-loc-close-btn");
    const locGpsBtn = document.getElementById("tc-loc-gps-btn");
    const locStatus = document.getElementById("tc-loc-status");
    const locManualForm = document.getElementById("tc-loc-manual-form");
    const locLatInput = document.getElementById("tc-loc-lat");
    const locLngInput = document.getElementById("tc-loc-lng");
    const locCityInput = document.getElementById("tc-loc-city");
    const locStateInput = document.getElementById("tc-loc-state");
    const locPinInput = document.getElementById("tc-loc-pincode");
    const locHouseInput = document.getElementById("tc-loc-house");
    const locAddrInput = document.getElementById("tc-loc-address");
    const locLandmarkInput = document.getElementById("tc-loc-landmark");
    const locEditIdInput = document.getElementById("tc-loc-edit-id");
    const locLabelSpan = document.getElementById("nav-location-label");
    const drawerLabelSpan = document.getElementById("tc-mdrawer-loc-label");
    const savedAddressesList = document.getElementById("tc-saved-addresses-list");
    const locDistancePill = document.getElementById("tc-loc-distance-pill");
    const locResolvedBox = document.getElementById("tc-loc-resolved-box");
    const locResolvedText = document.getElementById("tc-loc-resolved-text");
    const locGpsDebug = document.getElementById("tc-loc-gps-debug");
    const locApplyDetectedBtn = document.getElementById("tc-loc-apply-detected-btn");
    const locBottomFeedback = document.getElementById("tc-loc-bottom-feedback");
    const locReviewBtn = document.getElementById("tc-loc-review-btn");
    const locConfirmBox = document.getElementById("tc-loc-confirm-box");
    const locConfirmSummary = document.getElementById("tc-loc-confirm-summary");
    const locConfirmCityInput = document.getElementById("tc-loc-confirm-city");
    const locConfirmStateInput = document.getElementById("tc-loc-confirm-state");
    const locConfirmPinInput = document.getElementById("tc-loc-confirm-pincode");
    const locConfirmAddrInput = document.getElementById("tc-loc-confirm-address");
    const locConfirmBack = document.getElementById("tc-loc-confirm-back");
    const locConfirmSave = document.getElementById("tc-loc-confirm-save");
    const locFormActions = document.getElementById("tc-loc-form-actions");
    const locSaveAccountChk = document.getElementById("tc-loc-save-account");
    const locAccountExtra = document.getElementById("tc-loc-account-extra");
    const locNewSavedBtn = document.getElementById("tc-loc-new-saved-btn");
    const locAccLabelInput = document.getElementById("tc-loc-acc-label");
    const locAccLabelPills = document.getElementById("tc-loc-label-pills");
    const locAccDefaultChk = document.getElementById("tc-loc-acc-default");
    const locSearchInput = document.getElementById("tc-loc-search-input");
    const locSearchClear = document.getElementById("tc-loc-search-clear");
    const locSearchResults = document.getElementById("tc-loc-search-results");
    const locPresetChipsWrap = document.getElementById("tc-loc-preset-chips");

    let STORE_KANPUR_LAT = 26.483057;
    let STORE_KANPUR_LNG = 80.288212;
    let DELIVERY_RADIUS_KM = 10.0;

    let KANPUR_AREA_PRESETS = [
        { id: "geeta-nagar", name: "Geeta Nagar / Kakadeo", area: "Geeta Nagar, Chhapeda Pulia", pincode: "208025", latitude: "26.483057", longitude: "80.288212", keywords: "geeta nagar chhapeda pulia kakadeo rawatpur sharda nagar" },
        { id: "kakadeo", name: "Kakadeo", area: "Kakadeo", pincode: "208025", latitude: "26.479200", longitude: "80.295200", keywords: "kakadeo coaching mandi devki" },
        { id: "sharda-nagar", name: "Sharda Nagar", area: "Sharda Nagar", pincode: "208025", latitude: "26.488200", longitude: "80.284500", keywords: "sharda nagar chhapera chhapeda pulia" },
        { id: "swaroop-nagar", name: "Swaroop Nagar", area: "Swaroop Nagar", pincode: "208002", latitude: "26.472500", longitude: "80.313000", keywords: "swaroop nagar emerald motijheel" },
        { id: "arya-nagar", name: "Arya Nagar", area: "Arya Nagar", pincode: "208002", latitude: "26.478500", longitude: "80.317000", keywords: "arya nagar khalasi line" },
        { id: "gumti-5", name: "Gumti No. 5", area: "Gumti No. 5", pincode: "208012", latitude: "26.466000", longitude: "80.310000", keywords: "gumti no 5 darshan purwa" },
        { id: "civil-lines", name: "Civil Lines", area: "Civil Lines", pincode: "208001", latitude: "26.469900", longitude: "80.349000", keywords: "civil lines mall road naveen market" },
        { id: "kalyanpur", name: "Kalyanpur", area: "Kalyanpur", pincode: "208017", latitude: "26.501500", longitude: "80.258000", keywords: "kalyanpur iit kanpur indira nagar" },
        { id: "rawatpur", name: "Rawatpur", area: "Rawatpur", pincode: "208019", latitude: "26.476500", longitude: "80.303500", keywords: "rawatpur gaon station" },
        { id: "lajpat-nagar", name: "Lajpat Nagar", area: "Lajpat Nagar", pincode: "208005", latitude: "26.463800", longitude: "80.306500", keywords: "lajpat nagar pandu nagar" },
        { id: "vijay-nagar", name: "Vijay Nagar", area: "Vijay Nagar", pincode: "208005", latitude: "26.466200", longitude: "80.289500", keywords: "vijay nagar fazalganj" },
        { id: "tilak-nagar", name: "Tilak Nagar", area: "Tilak Nagar", pincode: "208002", latitude: "26.480500", longitude: "80.323800", keywords: "tilak nagar parwati bagla" },
        { id: "nawabganj", name: "Nawabganj", area: "Nawabganj", pincode: "208002", latitude: "26.494500", longitude: "80.310500", keywords: "nawabganj azad nagar vishnupuri" },
        { id: "govind-nagar", name: "Govind Nagar", area: "Govind Nagar", pincode: "208006", latitude: "26.453000", longitude: "80.308000", keywords: "govind nagar ranjit nagar" },
        { id: "kidwai-nagar", name: "Kidwai Nagar", area: "Kidwai Nagar", pincode: "208011", latitude: "26.438500", longitude: "80.326000", keywords: "kidwai nagar saket nagar" },
        { id: "barra", name: "Barra", area: "Barra", pincode: "208027", latitude: "26.425500", longitude: "80.288500", keywords: "barra world bank karrahi" },
    ];
    let activePresetId = null;

    function hydrateLocationConfig(cfg) {
        if (!cfg || typeof cfg !== "object") return;
        const st = cfg.store;
        if (st && Number.isFinite(Number(st.latitude)) && Number.isFinite(Number(st.longitude))) {
            STORE_KANPUR_LAT = Number(st.latitude);
            STORE_KANPUR_LNG = Number(st.longitude);
        }
        if (Number.isFinite(Number(cfg.delivery_radius_km)) && Number(cfg.delivery_radius_km) > 0) {
            DELIVERY_RADIUS_KM = Number(cfg.delivery_radius_km);
        }
        if (Array.isArray(cfg.localities) && cfg.localities.length > 0) {
            KANPUR_AREA_PRESETS = cfg.localities;
        }
    }

    try {
        const cfgEl = document.getElementById("tc-location-config-data");
        if (cfgEl && cfgEl.textContent) {
            hydrateLocationConfig(JSON.parse(cfgEl.textContent));
        }
    } catch (e) {}

    let locationConfigPromise = null;
    function syncLocationConfigFromServer() {
        if (locationConfigPromise) return locationConfigPromise;
        locationConfigPromise = fetch("/api/location/config/", { credentials: "same-origin" })
            .then(res => (res.ok ? res.json() : null))
            .then(cfg => {
                if (cfg) {
                    hydrateLocationConfig(cfg);
                    renderPresetChips();
                }
            })
            .catch(() => {});
        return locationConfigPromise;
    }

    function calcEstimatedRoadKm(straightKm) {
        if (!Number.isFinite(straightKm)) return null;
        return Math.round(straightKm * 1.3 * 100) / 100;
    }

    function calcDistanceKmToStore(lat, lng) {
        const numLat = Number(lat);
        const numLng = Number(lng);
        if (!Number.isFinite(numLat) || !Number.isFinite(numLng)) return null;
        const toRad = (deg) => (deg * Math.PI) / 180;
        const dLat = toRad(numLat - STORE_KANPUR_LAT);
        const dLng = toRad(numLng - STORE_KANPUR_LNG);
        const a =
            Math.sin(dLat / 2) * Math.sin(dLat / 2) +
            Math.cos(toRad(STORE_KANPUR_LAT)) *
                Math.cos(toRad(numLat)) *
                Math.sin(dLng / 2) *
                Math.sin(dLng / 2);
        return Math.round(6371 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a)) * 100) / 100;
    }
    let revGeoTimer = null;
    let revGeoAbort = null;
    let activeRevGeoSeq = 0;
    let lastGpsMeta = null;
    let lastDetectedAddress = null;
    let isConfirmSaving = false;
    let cachedAddresses = [];

    function isKanpurCityText(val) {
        return String(val || "").toLowerCase().includes("kanpur");
    }

    function isKanpurPincode(val) {
        return /^208[0-9]{3}$/.test(String(val || "").trim());
    }

    function combineHouseAndStreet(house, street) {
        const h = String(house || "").trim();
        const s = String(street || "").trim();
        if (!h) return s;
        if (!s) return h;
        if (s.toLowerCase().startsWith(h.toLowerCase())) return s;
        return `${h}, ${s}`;
    }

    function syncAllLocationLabels(text) {
        const display = text || "Kanpur, UP";
        if (locLabelSpan) locLabelSpan.textContent = display;
        if (drawerLabelSpan) drawerLabelSpan.textContent = display;
    }

    function setActiveAddressLabel(labelVal) {
        const normalized = ["Home", "Work", "Other"].includes(labelVal) ? labelVal : "Home";
        if (locAccLabelInput) locAccLabelInput.value = normalized;
        if (locAccLabelPills) {
            locAccLabelPills.querySelectorAll(".tc-loc-label-pill").forEach(btn => {
                btn.classList.toggle("is-active", btn.dataset.label === normalized);
            });
        }
    }

    function updateDistancePill(lat, lng, serverDistanceInfo) {
        if (!locDistancePill) return;
        const distKm =
            serverDistanceInfo && typeof serverDistanceInfo.straight_line_distance_km === "number"
                ? serverDistanceInfo.straight_line_distance_km
                : calcDistanceKmToStore(lat, lng);
        if (distKm === null) {
            locDistancePill.style.display = "none";
            return;
        }
        const estRoadKm =
            serverDistanceInfo && typeof serverDistanceInfo.estimated_road_distance_km === "number"
                ? serverDistanceInfo.estimated_road_distance_km
                : calcEstimatedRoadKm(distKm);
        const roadSuffix = estRoadKm !== null ? ` (~${estRoadKm} km est. road)` : "";
        locDistancePill.style.display = "inline-flex";
        if (distKm <= DELIVERY_RADIUS_KM) {
            locDistancePill.className = "tc-loc-distance-pill is-ok";
            locDistancePill.textContent = `✓ ${distKm} km straight-line from Geeta Nagar Store${roadSuffix} • Deliverable`;
        } else {
            locDistancePill.className = "tc-loc-distance-pill is-far";
            locDistancePill.textContent = `✕ ${distKm} km straight-line from Geeta Nagar Store${roadSuffix} • Not Deliverable (Max ${DELIVERY_RADIUS_KM} km)`;
        }
    }

    function renderPresetChips() {
        if (!locPresetChipsWrap) return;
        locPresetChipsWrap.innerHTML = KANPUR_AREA_PRESETS.slice(0, 8).map(p => `
            <button
                type="button"
                class="tc-loc-preset-chip${activePresetId === p.id ? " is-active" : ""}"
                data-preset-id="${escapeHtml(p.id)}"
                role="listitem"
            >📍 ${escapeHtml(p.name)}</button>
        `).join("");
    }

    function hideSearchResults() {
        if (locSearchResults) {
            locSearchResults.style.display = "none";
            locSearchResults.innerHTML = "";
        }
    }

    function applyKanpurPreset(preset) {
        if (!preset) return;
        activePresetId = preset.id;
        renderPresetChips();
        hideSearchResults();
        hideRestrictionBox();
        if (locSearchInput) locSearchInput.value = preset.name;
        if (locSearchClear) locSearchClear.style.display = "inline-flex";
        lastGpsMeta = { source: `Selected Locality (${preset.area})` };
        if (locCityInput && locCityInput.dataset.userEdited !== "1") {
            locCityInput.value = "Kanpur";
            locCityInput.dataset.autofilled = "1";
        }
        if (locStateInput && locStateInput.dataset.userEdited !== "1") {
            locStateInput.value = "Uttar Pradesh";
            locStateInput.dataset.autofilled = "1";
        }
        if (locPinInput && preset.pincode && (!locPinInput.value.trim() || locPinInput.dataset.autofilled === "1") && locPinInput.dataset.userEdited !== "1") {
            locPinInput.value = preset.pincode;
            locPinInput.dataset.autofilled = "1";
        }
        if (locAddrInput && (!locAddrInput.value.trim() || locAddrInput.dataset.autofilled === "1") && locAddrInput.dataset.userEdited !== "1") {
            locAddrInput.value = preset.area;
            locAddrInput.dataset.autofilled = "1";
        }
        lastDetectedAddress = {
            city: "Kanpur",
            state: "Uttar Pradesh",
            pincode: preset.pincode,
            address_line: preset.area,
        };
        if (locApplyDetectedBtn) locApplyDetectedBtn.style.display = "inline-block";
        setModalCoordinates(preset.latitude, preset.longitude, false, false, { gpsMeta: lastGpsMeta });
        if (locResolvedBox && locResolvedText) {
            locResolvedText.textContent = `${preset.area}, Kanpur, Uttar Pradesh - ${preset.pincode}`;
            locResolvedBox.style.display = "block";
        }
        const distKm = calcDistanceKmToStore(preset.latitude, preset.longitude);
        if (distKm !== null && distKm > DELIVERY_RADIUS_KM) {
            showRestrictionBox(`${preset.name} is ${distKm} km from Geeta Nagar store (outside ${DELIVERY_RADIUS_KM} km delivery radius).`);
            setLocStatus(`${preset.name} (${distKm} km away) • Not Deliverable.`, "warn");
        } else {
            const distText = distKm !== null ? ` • ${distKm} km from Geeta Nagar Store (Deliverable)` : "";
            setLocStatus(`📍 Selected ${preset.area}${distText}. Add house/street details & click Review & Confirm.`, "active");
        }
    }

    function renderLocalitySuggestions(rawQuery) {
        if (!locSearchResults) return;
        const q = String(rawQuery || "").trim().toLowerCase();
        if (!q) {
            hideSearchResults();
            return;
        }
        const matches = KANPUR_AREA_PRESETS.filter(p =>
            p.name.toLowerCase().includes(q) ||
            p.area.toLowerCase().includes(q) ||
            p.pincode.includes(q) ||
            (p.keywords && p.keywords.toLowerCase().includes(q))
        ).slice(0, 8);

        if (!matches.length) {
            locSearchResults.innerHTML = `<div class="tc-loc-search-item" style="cursor:default;color:#64748b;">No matching Kanpur locality preset — use GPS or enter your Kanpur PIN code manually below.</div>`;
            locSearchResults.style.display = "block";
            return;
        }

        locSearchResults.innerHTML = matches.map(p => {
            const distKm = calcDistanceKmToStore(p.latitude, p.longitude);
            const distBadge = distKm !== null ? `${distKm} km • ${distKm <= DELIVERY_RADIUS_KM ? "Deliverable" : "Out of range"}` : "Kanpur";
            return `
                <button type="button" class="tc-loc-search-item" data-preset-id="${escapeHtml(p.id)}" role="option">
                    <span>
                        <strong>${escapeHtml(p.name)}</strong>
                        <span style="color:#64748b;font-size:11.5px;"> • Kanpur (${escapeHtml(p.pincode)})</span>
                    </span>
                    <span class="tc-loc-search-item-meta">${escapeHtml(distBadge)}</span>
                </button>
            `;
        }).join("");
        locSearchResults.style.display = "block";
    }

    renderPresetChips();

    if (locPresetChipsWrap) {
        locPresetChipsWrap.addEventListener("click", (e) => {
            const chip = e.target.closest(".tc-loc-preset-chip");
            if (!chip) return;
            const preset = KANPUR_AREA_PRESETS.find(p => p.id === chip.dataset.presetId);
            if (preset) applyKanpurPreset(preset);
        });
    }

    if (locSearchInput) {
        locSearchInput.addEventListener("input", () => {
            const val = locSearchInput.value || "";
            if (locSearchClear) locSearchClear.style.display = val.trim() ? "inline-flex" : "none";
            renderLocalitySuggestions(val);
        });
        locSearchInput.addEventListener("focus", () => {
            if ((locSearchInput.value || "").trim()) {
                renderLocalitySuggestions(locSearchInput.value);
            }
        });
    }

    if (locSearchClear && locSearchInput) {
        locSearchClear.addEventListener("click", () => {
            locSearchInput.value = "";
            locSearchClear.style.display = "none";
            hideSearchResults();
            locSearchInput.focus();
        });
    }

    if (locSearchResults) {
        locSearchResults.addEventListener("click", (e) => {
            const item = e.target.closest(".tc-loc-search-item[data-preset-id]");
            if (!item) return;
            const preset = KANPUR_AREA_PRESETS.find(p => p.id === item.dataset.presetId);
            if (preset) applyKanpurPreset(preset);
        });
    }

    document.addEventListener("click", (e) => {
        if (locSearchResults && !e.target.closest("#tc-loc-search-wrap")) {
            hideSearchResults();
        }
    });

    function updateDebugBox(lat, lng, gpsMeta) {
        if (!locGpsDebug) return;
        const numLat = Number(lat);
        const numLng = Number(lng);
        if (!Number.isFinite(numLat) || !Number.isFinite(numLng)) {
            locGpsDebug.style.display = "none";
            locGpsDebug.textContent = "";
            return;
        }
        const distKm = calcDistanceKmToStore(numLat, numLng);
        const parts = [`Coords: ${numLat.toFixed(6)}, ${numLng.toFixed(6)}`];
        if (gpsMeta && Number.isFinite(gpsMeta.accuracy)) {
            const acc = Math.round(gpsMeta.accuracy);
            const quality = acc <= 100 ? "High accuracy" : acc <= 500 ? "Moderate accuracy" : "Coarse/Low accuracy";
            parts.push(`GPS Accuracy: ±${acc} m (${quality})`);
        } else if (gpsMeta && gpsMeta.source) {
            parts.push(`Source: ${gpsMeta.source}`);
        }
        if (distKm !== null) {
            const estRoadKm = calcEstimatedRoadKm(distKm);
            parts.push(`Straight-line Distance: ${distKm} km` + (estRoadKm !== null ? ` (Est. road ~${estRoadKm} km)` : ""));
        }
        locGpsDebug.textContent = parts.join(" • ");
        locGpsDebug.style.display = "block";
    }

    function setBottomFeedback(msg, tone) {
        if (!locBottomFeedback) return;
        if (!msg) {
            locBottomFeedback.style.display = "none";
            locBottomFeedback.textContent = "";
            locBottomFeedback.className = "tc-loc-bottom-feedback";
            return;
        }
        locBottomFeedback.textContent = msg;
        locBottomFeedback.className =
            tone === "error" ? "tc-loc-bottom-feedback is-error" :
            tone === "warn" ? "tc-loc-bottom-feedback is-warn" :
            "tc-loc-bottom-feedback is-success";
        locBottomFeedback.style.display = "block";
    }

    function setLocStatus(msg, tone) {
        if (locStatus) {
            locStatus.textContent = msg || "";
            locStatus.style.color =
                tone === "error" ? "#b91c1c" :
                tone === "warn" ? "#b45309" :
                tone === "active" ? "#0f766e" : "#475569";
        }
        if (tone === "error" || tone === "warn") {
            setBottomFeedback(msg, tone);
        } else if (tone === "active" && msg) {
            setBottomFeedback("", "");
        }
    }

    [locPinInput, locHouseInput, locAddrInput, locCityInput, locStateInput].forEach(el => {
        if (el) {
            el.addEventListener("input", () => {
                delete el.dataset.autofilled;
                el.dataset.userEdited = "1";
            });
        }
    });

    function applyResolvedFieldIfAllowed(inputEl, newVal) {
        if (!inputEl || !newVal) return;
        if (inputEl.dataset.userEdited === "1") return;
        if (!inputEl.value.trim() || inputEl.dataset.autofilled === "1") {
            inputEl.value = newVal;
            inputEl.dataset.autofilled = "1";
        }
    }

    if (locApplyDetectedBtn) {
        locApplyDetectedBtn.addEventListener("click", () => {
            if (!lastDetectedAddress) return;
            if (locCityInput && lastDetectedAddress.city) {
                locCityInput.value = lastDetectedAddress.city;
                delete locCityInput.dataset.userEdited;
                locCityInput.dataset.autofilled = "1";
            }
            if (locStateInput && lastDetectedAddress.state) {
                locStateInput.value = lastDetectedAddress.state;
                delete locStateInput.dataset.userEdited;
                locStateInput.dataset.autofilled = "1";
            }
            if (locPinInput && lastDetectedAddress.pincode) {
                locPinInput.value = lastDetectedAddress.pincode;
                delete locPinInput.dataset.userEdited;
                locPinInput.dataset.autofilled = "1";
            }
            if (locAddrInput && lastDetectedAddress.address_line) {
                locAddrInput.value = lastDetectedAddress.address_line;
                delete locAddrInput.dataset.userEdited;
                locAddrInput.dataset.autofilled = "1";
            }
            setLocStatus("Applied detected address to form. You can still edit any field below.", "active");
        });
    }

    async function reverseGeocodePin(lat, lng, allowFillUntouched, options) {
        const opts = options || {};
        const reqSeq = ++activeRevGeoSeq;
        if (revGeoAbort) {
            try { revGeoAbort.abort(); } catch (e) {}
        }
        revGeoAbort = typeof AbortController !== "undefined" ? new AbortController() : null;
        if (locResolvedBox && locResolvedText) {
            locResolvedText.textContent = `Resolving address for ${Number(lat).toFixed(5)}, ${Number(lng).toFixed(5)}...`;
            locResolvedBox.style.display = "block";
        }
        if (locApplyDetectedBtn) locApplyDetectedBtn.style.display = "none";
        try {
            const freshParam = opts.fresh ? "&fresh=1" : "";
            const url = `/api/location/reverse-geocode/?lat=${encodeURIComponent(lat)}&lng=${encodeURIComponent(lng)}${freshParam}`;
            const res = await fetch(url, {
                credentials: "same-origin",
                cache: "no-store",
                signal: revGeoAbort ? revGeoAbort.signal : undefined,
            });
            if (reqSeq !== activeRevGeoSeq) return;
            const curLat = Number(locLatInput?.value || "");
            const curLng = Number(locLngInput?.value || "");
            if (
                Number.isFinite(curLat) &&
                Number.isFinite(curLng) &&
                (Math.abs(curLat - Number(lat)) > 0.0005 || Math.abs(curLng - Number(lng)) > 0.0005)
            ) {
                return;
            }
            if (!res.ok) {
                if (locResolvedBox && locResolvedText) {
                    locResolvedText.textContent = "Address lookup unavailable — coordinates preserved; enter address below.";
                    locResolvedBox.style.display = "block";
                }
                return;
            }
            const data = await res.json();
            if (reqSeq !== activeRevGeoSeq) return;
            const addr = data && data.address ? data.address : {};
            const readableParts = [addr.locality, addr.area, addr.city, addr.state].filter(Boolean);
            const dedupParts = readableParts.filter((p, i) => readableParts.indexOf(p) === i);
            let readable = dedupParts.join(", ");
            if (addr.pincode && readable) {
                readable += ` - ${addr.pincode}`;
            }
            const finalText = readable || addr.display_name || "";
            if (data.available && (finalText || addr.address_line || addr.pincode)) {
                lastDetectedAddress = {
                    city: addr.city || "",
                    state: addr.state || "",
                    pincode: addr.pincode || "",
                    address_line: addr.address_line || addr.locality || addr.area || "",
                };
                if (locResolvedBox && locResolvedText) {
                    locResolvedText.textContent = finalText || addr.address_line;
                    locResolvedBox.style.display = "block";
                }
                if (locApplyDetectedBtn) {
                    locApplyDetectedBtn.style.display = "inline-block";
                }
                if (data.store_distance) {
                    updateDistancePill(lat, lng, data.store_distance);
                }
                if (allowFillUntouched) {
                    applyResolvedFieldIfAllowed(locCityInput, addr.city);
                    applyResolvedFieldIfAllowed(locStateInput, addr.state);
                    if (addr.pincode) {
                        applyResolvedFieldIfAllowed(locPinInput, addr.pincode);
                    } else if (locPinInput && locPinInput.dataset.userEdited !== "1" && locPinInput.dataset.autofilled === "1") {
                        locPinInput.value = "";
                        delete locPinInput.dataset.autofilled;
                    }
                    applyResolvedFieldIfAllowed(locAddrInput, addr.address_line);
                }
                if (!addr.pincode && locResolvedBox && locResolvedText) {
                    locResolvedText.textContent = `${finalText || addr.address_line} • PIN not verified by map lookup — please enter your 6-digit Kanpur PIN manually below.`;
                }
            } else {
                lastDetectedAddress = null;
                if (allowFillUntouched && locPinInput && locPinInput.dataset.userEdited !== "1" && locPinInput.dataset.autofilled === "1") {
                    locPinInput.value = "";
                    delete locPinInput.dataset.autofilled;
                }
                if (locResolvedBox && locResolvedText) {
                    locResolvedText.textContent = "Coordinates captured — exact street/PIN unavailable, please enter address & 6-digit PIN manually below.";
                    locResolvedBox.style.display = "block";
                }
            }
        } catch (err) {
            if (err && err.name === "AbortError") return;
            console.warn("Reverse geocode fallback:", err);
            if (locResolvedBox && locResolvedText) {
                locResolvedText.textContent = "Coordinates captured — address lookup unavailable, please fill in manually below.";
                locResolvedBox.style.display = "block";
            }
        }
    }

    function setModalCoordinates(lat, lng, shouldReverseGeocode, allowFillUntouched, options) {
        const opts = options || {};
        const numLat = Number(lat);
        const numLng = Number(lng);
        if (!Number.isFinite(numLat) || !Number.isFinite(numLng)) return;
        const fixedLat = numLat.toFixed(6);
        const fixedLng = numLng.toFixed(6);
        if (locLatInput) locLatInput.value = fixedLat;
        if (locLngInput) locLngInput.value = fixedLng;
        updateDistancePill(numLat, numLng);
        updateDebugBox(numLat, numLng, opts.gpsMeta || lastGpsMeta);
        if (shouldReverseGeocode) {
            clearTimeout(revGeoTimer);
            if (opts.immediate) {
                reverseGeocodePin(fixedLat, fixedLng, allowFillUntouched, { fresh: Boolean(opts.fresh) });
            } else {
                revGeoTimer = setTimeout(
                    () => reverseGeocodePin(fixedLat, fixedLng, allowFillUntouched, { fresh: Boolean(opts.fresh) }),
                    250
                );
            }
        }
    }

    if (locAccLabelPills) {
        locAccLabelPills.addEventListener("click", (e) => {
            const pill = e.target.closest(".tc-loc-label-pill");
            if (!pill) return;
            setActiveAddressLabel(pill.dataset.label || "Home");
        });
    }

    async function loadSavedAddressesIntoModal() {
        if (!savedAddressesList || !window.TIPSYCART_IS_AUTHENTICATED) return;
        try {
            const res = await fetch("/api/customer/addresses/", { credentials: "same-origin" });
            if (!res.ok) return;
            const data = await res.json();
            cachedAddresses = Array.isArray(data.addresses) ? data.addresses : [];
            if (!cachedAddresses.length) {
                savedAddressesList.innerHTML = "<div style='font-size:12px;color:#64748b;'>No saved addresses yet.</div>";
                return;
            }
            savedAddressesList.innerHTML = cachedAddresses.map(a => {
                const isActive = window.TIPSYCART_SELECTED_LOCATION && Number(window.TIPSYCART_SELECTED_LOCATION.address_id) === Number(a.id);
                return `
                <div class="tc-saved-addr-card">
                    <div style="min-width:0;flex:1;">
                        <div class="tc-addr-badge-row">
                            <span class="tc-addr-pill">${escapeHtml(a.label)}</span>
                            ${a.is_default ? `<span class="tc-addr-pill is-default">DEFAULT</span>` : ""}
                            ${isActive ? `<span class="tc-addr-pill is-active">ACTIVE</span>` : ""}
                            <strong>${escapeHtml(a.full_name)}</strong>
                        </div>
                        <span>${escapeHtml(a.address_line)}${a.landmark ? `, ${escapeHtml(a.landmark)}` : ""}, ${escapeHtml(a.city)} - ${escapeHtml(a.pincode)}</span>
                    </div>
                    <div class="tc-saved-addr-actions">
                        <button type="button" class="tc-loc-apply-btn tc-use-saved-addr" data-address-id="${a.id}" style="padding:4px 9px;font-size:11px;">Use</button>
                        <button type="button" class="tc-saved-addr-btn tc-edit-saved-addr" data-address-id="${a.id}">Edit</button>
                        ${!a.is_default ? `<button type="button" class="tc-saved-addr-btn tc-def-saved-addr" data-address-id="${a.id}">Default</button>` : ""}
                        <button type="button" class="tc-saved-addr-btn danger tc-del-saved-addr" data-address-id="${a.id}">Delete</button>
                    </div>
                </div>
            `;
            }).join("");
        } catch (err) {
            console.warn("Could not load saved addresses:", err);
        }
    }

    function showConfirmStep(show) {
        if (locConfirmBox) locConfirmBox.style.display = show ? "block" : "none";
        if (locFormActions) locFormActions.style.display = show ? "none" : "flex";
        if (show && locConfirmBox) {
            setTimeout(() => {
                try { locConfirmBox.scrollIntoView({ behavior: "smooth", block: "nearest" }); } catch (e) {}
            }, 60);
        }
    }

    const FIRST_VISIT_LOC_KEY = "tc_location_selected_v1";
    const SESSION_DISMISS_LOC_KEY = "tc_location_dismissed_session_v1";
    const CURRENT_USER_KEY = String(window.TIPSYCART_USER_KEY || "guest");
    const locRestrictionBox = document.getElementById("tc-loc-restriction-box");
    const locRestrictionText = document.getElementById("tc-loc-restriction-text");
    const locChangeBtn = document.getElementById("tc-loc-change-btn");

    function showRestrictionBox(msg) {
        if (!locRestrictionBox) return;
        if (locRestrictionText && msg) {
            locRestrictionText.textContent = msg;
        }
        locRestrictionBox.style.display = "block";
    }

    function hideRestrictionBox() {
        if (locRestrictionBox) locRestrictionBox.style.display = "none";
    }

    function getSavedLocalLocation() {
        try {
            const raw = localStorage.getItem(FIRST_VISIT_LOC_KEY);
            if (!raw) return null;
            const parsed = JSON.parse(raw);
            if (!parsed || parsed.dismissed) return null;
            if (parsed.user_key && parsed.user_key !== "guest" && parsed.user_key !== CURRENT_USER_KEY) {
                return null;
            }
            const lat = Number(parsed.latitude);
            const lng = Number(parsed.longitude);
            const hasCoords = parsed.latitude !== null && parsed.latitude !== "" && Number.isFinite(lat) && Number.isFinite(lng);
            const hasManualKanpur = isKanpurCityText(parsed.city) && isKanpurPincode(parsed.pincode);
            if (!hasCoords && !hasManualKanpur && !parsed.address_id) return null;
            return parsed;
        } catch (e) {
            return null;
        }
    }

    function markLocationSelectedLocally(locObj) {
        if (!locObj || locObj.dismissed) return;
        const lat = Number(locObj.latitude);
        const lng = Number(locObj.longitude);
        const hasCoords = locObj.latitude !== null && locObj.latitude !== "" && Number.isFinite(lat) && Number.isFinite(lng);
        const hasManualKanpur = isKanpurCityText(locObj.city) && isKanpurPincode(locObj.pincode);
        if (!hasCoords && !hasManualKanpur && !locObj.address_id) return;
        try {
            const toStore = Object.assign({}, locObj, { user_key: CURRENT_USER_KEY });
            localStorage.setItem(FIRST_VISIT_LOC_KEY, JSON.stringify(toStore));
            sessionStorage.removeItem(SESSION_DISMISS_LOC_KEY);
        } catch (e) {}
    }

    function markLocationDismissedForSession() {
        try {
            sessionStorage.setItem(SESSION_DISMISS_LOC_KEY, "1");
        } catch (e) {}
    }

    function openLocationModal() {
        if (!locModal) return;
        syncLocationConfigFromServer();
        hideRestrictionBox();
        setBottomFeedback("", "");
        document.body.classList.add("tc-modal-open");
        locModal.style.display = "flex";
        showConfirmStep(false);
        const custLat = parseFloat(locLatInput?.value || "");
        const custLng = parseFloat(locLngInput?.value || "");
        if (Number.isFinite(custLat) && Number.isFinite(custLng)) {
            updateDistancePill(custLat, custLng);
            updateDebugBox(custLat, custLng, lastGpsMeta || { source: "Saved Location" });
        }
        loadSavedAddressesIntoModal();
    }

    function closeLocationModal(dismissForSession) {
        if (locModal) locModal.style.display = "none";
        document.body.classList.remove("tc-modal-open");
        if (dismissForSession) {
            markLocationDismissedForSession();
        }
    }

    if (locChangeBtn) {
        locChangeBtn.addEventListener("click", () => {
            hideRestrictionBox();
            setBottomFeedback("", "");
            showConfirmStep(false);
            if (locPinInput) locPinInput.focus();
        });
    }

    if (locBtn && locModal) {
        locBtn.addEventListener("click", openLocationModal);
        if (locCloseBtn) {
            locCloseBtn.addEventListener("click", () => {
                closeLocationModal(true);
            });
        }
        locModal.addEventListener("click", (e) => {
            if (e.target === locModal) {
                closeLocationModal(true);
            }
        });
        document.addEventListener("keydown", (e) => {
            if (e.key === "Escape" && locModal.style.display !== "none") {
                closeLocationModal(true);
            }
        });

        // First-visit centered location modal (no automatic GPS permission prompt)
        (function checkFirstVisitLocation() {
            const path = window.location.pathname || "/";
            const skipPaths = ["/accounts/", "/admin/", "/delivery/", "/staff/"];
            if (skipPaths.some(prefix => path.startsWith(prefix))) return;

            const serverLoc = window.TIPSYCART_SELECTED_LOCATION || {};
            const hasServerLoc = Boolean(
                (serverLoc.latitude &&
                    serverLoc.longitude &&
                    Number.isFinite(Number(serverLoc.latitude)) &&
                    Number.isFinite(Number(serverLoc.longitude))) ||
                (isKanpurCityText(serverLoc.city) && isKanpurPincode(serverLoc.pincode)) ||
                serverLoc.address_id
            );
            const savedLoc = getSavedLocalLocation();

            if (hasServerLoc) {
                markLocationSelectedLocally(serverLoc);
                return;
            }

            if (savedLoc) {
                const hasSavedCoords =
                    savedLoc.latitude !== null &&
                    savedLoc.latitude !== "" &&
                    Number.isFinite(Number(savedLoc.latitude)) &&
                    Number.isFinite(Number(savedLoc.longitude));
                const distKm = hasSavedCoords ? calcDistanceKmToStore(savedLoc.latitude, savedLoc.longitude) : null;
                if (distKm !== null && distKm > DELIVERY_RADIUS_KM) {
                    try { localStorage.removeItem(FIRST_VISIT_LOC_KEY); } catch (e) {}
                } else {
                    syncAllLocationLabels(savedLoc.display);
                    if (locLatInput) locLatInput.value = hasSavedCoords ? String(savedLoc.latitude) : "";
                    if (locLngInput) locLngInput.value = hasSavedCoords ? String(savedLoc.longitude) : "";
                    if (locCityInput && savedLoc.city) locCityInput.value = savedLoc.city;
                    if (locStateInput && savedLoc.state) locStateInput.value = savedLoc.state;
                    if (locPinInput && savedLoc.pincode) locPinInput.value = savedLoc.pincode;
                    if (locAddrInput && savedLoc.address_line) locAddrInput.value = savedLoc.address_line;
                    if (locLandmarkInput && savedLoc.landmark) locLandmarkInput.value = savedLoc.landmark;
                    fetch("/api/location/select/", {
                        method: "POST",
                        headers: {
                            "Content-Type": "application/json",
                            "X-CSRFToken": getCookieValue("csrftoken"),
                        },
                        body: JSON.stringify(
                            savedLoc.address_id
                                ? { address_id: savedLoc.address_id }
                                : {
                                      label: savedLoc.label || "Selected Location",
                                      city: savedLoc.city || "Kanpur",
                                      state: savedLoc.state || "Uttar Pradesh",
                                      pincode: savedLoc.pincode || "",
                                      address_line: savedLoc.address_line || "",
                                      landmark: savedLoc.landmark || "",
                                      latitude: hasSavedCoords ? savedLoc.latitude : null,
                                      longitude: hasSavedCoords ? savedLoc.longitude : null,
                                  }
                        ),
                    })
                        .then(r => r.json().then(d => ({ ok: r.ok, data: d })))
                        .then(({ ok, data }) => {
                            if (ok && data && data.success && data.location) {
                                markLocationSelectedLocally(data.location);
                                syncAllLocationLabels(data.location.display);
                            } else if (data && data.serviceable === false) {
                                try { localStorage.removeItem(FIRST_VISIT_LOC_KEY); } catch (e) {}
                                syncAllLocationLabels("Kanpur, UP");
                            }
                        })
                        .catch(() => {});
                    return;
                }
            }

            let dismissedSession = false;
            try {
                dismissedSession = sessionStorage.getItem(SESSION_DISMISS_LOC_KEY) === "1";
            } catch (e) {}

            if (!dismissedSession) {
                openLocationModal();
            }
        })();

        if (locSaveAccountChk && locAccountExtra) {
            locSaveAccountChk.addEventListener("change", () => {
                locAccountExtra.style.display = locSaveAccountChk.checked ? "grid" : "none";
            });
        }
        if (locNewSavedBtn && locSaveAccountChk) {
            locNewSavedBtn.addEventListener("click", () => {
                if (locEditIdInput) locEditIdInput.value = "";
                setActiveAddressLabel("Home");
                if (locAccDefaultChk) locAccDefaultChk.checked = true;
                locSaveAccountChk.checked = true;
                if (locAccountExtra) locAccountExtra.style.display = "grid";
                if (locAddrInput) locAddrInput.focus();
            });
        }

        document.querySelectorAll('form[action*="logout"]').forEach(form => {
            form.addEventListener("submit", () => {
                try {
                    localStorage.removeItem(FIRST_VISIT_LOC_KEY);
                    sessionStorage.removeItem(SESSION_DISMISS_LOC_KEY);
                } catch (e) {}
            });
        });

        if (locGpsBtn) {
            const handleGpsSuccess = (pos) => {
                locGpsBtn.disabled = false;
                activePresetId = null;
                renderPresetChips();
                const accMeters = Number.isFinite(pos?.coords?.accuracy) ? Math.round(pos.coords.accuracy) : null;
                lastGpsMeta = { source: "GPS", accuracy: accMeters };
                locGpsBtn.textContent = "🔄 Retry High-Accuracy GPS";
                setModalCoordinates(pos.coords.latitude, pos.coords.longitude, true, true, {
                    immediate: true,
                    fresh: true,
                    gpsMeta: lastGpsMeta,
                });
                const distKm = calcDistanceKmToStore(pos.coords.latitude, pos.coords.longitude);
                const distPart = distKm !== null ? ` • ${distKm} km from Geeta Nagar store` : "";
                const accText = accMeters !== null ? ` (±${accMeters} m)` : "";
                if (distKm !== null && distKm > DELIVERY_RADIUS_KM) {
                    showRestrictionBox(`Your GPS location (${Number(pos.coords.latitude).toFixed(5)}, ${Number(pos.coords.longitude).toFixed(5)}) is ${distKm} km from Geeta Nagar store (outside ${DELIVERY_RADIUS_KM} km delivery radius).`);
                    setLocStatus(`📍 GPS${accText}${distPart}. Outside 10 km radius — retry GPS, choose a Kanpur area above, or enter your Kanpur PIN manually.`, "warn");
                } else if (accMeters !== null && accMeters > 500) {
                    hideRestrictionBox();
                    setLocStatus(`⚠️ Coarse GPS accuracy${accText}${distPart}. Tap Retry High-Accuracy GPS or verify your Kanpur locality and address manually below.`, "warn");
                } else {
                    hideRestrictionBox();
                    setLocStatus(`📍 High-accuracy GPS${accText}${distPart}. Review detected address and confirm below.`, "active");
                }
            };

            const handleGpsFinalError = (err) => {
                locGpsBtn.disabled = false;
                locGpsBtn.textContent = "🔄 Retry GPS Location";
                let msg = "Could not detect GPS location. Search your Kanpur locality or enter your address manually below.";
                if (err && err.code === 1) {
                    msg = "Location permission was denied. Allow location access in browser settings, or enter your Kanpur address manually below.";
                } else if (err && err.code === 2) {
                    msg = "Device GPS unavailable right now. Please pick a Kanpur locality above or enter your PIN code manually.";
                } else if (err && err.code === 3) {
                    msg = "High-accuracy GPS timed out. Tap Retry outdoors or enter your Kanpur address manually below.";
                }
                setLocStatus(msg, "error");
            };

            locGpsBtn.addEventListener("click", async () => {
                const isLocalhost = location.hostname === "localhost" || location.hostname === "127.0.0.1";
                if (!window.isSecureContext && !isLocalhost) {
                    setLocStatus("GPS requires a secure HTTPS connection. Please search your Kanpur locality or enter your address manually below.", "error");
                    return;
                }
                if (!navigator.geolocation) {
                    setLocStatus("Your browser does not support GPS location. Please search your Kanpur locality or enter your address manually.", "error");
                    return;
                }
                if (navigator.permissions && navigator.permissions.query) {
                    try {
                        const perm = await navigator.permissions.query({ name: "geolocation" });
                        if (perm && perm.state === "denied") {
                            setLocStatus("Browser location permission is blocked. Enable Location for tipsycart.in in browser site settings, or enter your address manually below.", "error");
                            return;
                        }
                    } catch (e) {}
                }
                hideRestrictionBox();
                setBottomFeedback("", "");
                locGpsBtn.disabled = true;
                locGpsBtn.textContent = "⏳ Getting live GPS fix...";
                setLocStatus("Requesting fresh high-accuracy GPS coordinates...", "info");
                navigator.geolocation.getCurrentPosition(
                    handleGpsSuccess,
                    (err) => {
                        if (err && err.code === 3) {
                            navigator.geolocation.getCurrentPosition(
                                handleGpsSuccess,
                                handleGpsFinalError,
                                { enableHighAccuracy: false, timeout: 10000, maximumAge: 0 }
                            );
                            return;
                        }
                        handleGpsFinalError(err);
                    },
                    { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
                );
            });
        }

        if (savedAddressesList) {
            savedAddressesList.addEventListener("click", async (e) => {
                const useBtn = e.target.closest(".tc-use-saved-addr");
                const editBtn = e.target.closest(".tc-edit-saved-addr");
                const defBtn = e.target.closest(".tc-def-saved-addr");
                const delBtn = e.target.closest(".tc-del-saved-addr");

                if (editBtn) {
                    const addrObj = cachedAddresses.find(a => a.id === Number(editBtn.dataset.addressId));
                    if (!addrObj) return;
                    if (locEditIdInput) locEditIdInput.value = String(addrObj.id);
                    setActiveAddressLabel(addrObj.label || "Home");
                    if (locAccDefaultChk) locAccDefaultChk.checked = Boolean(addrObj.is_default);
                    if (locCityInput) {
                        locCityInput.value = addrObj.city || "Kanpur";
                        locCityInput.dataset.userEdited = "1";
                    }
                    if (locStateInput) {
                        locStateInput.value = addrObj.state || "Uttar Pradesh";
                        locStateInput.dataset.userEdited = "1";
                    }
                    if (locPinInput) {
                        locPinInput.value = addrObj.pincode || "";
                        delete locPinInput.dataset.autofilled;
                        locPinInput.dataset.userEdited = "1";
                    }
                    if (locHouseInput) locHouseInput.value = "";
                    if (locAddrInput) {
                        locAddrInput.value = addrObj.address_line || "";
                        locAddrInput.dataset.userEdited = "1";
                    }
                    if (locLandmarkInput) locLandmarkInput.value = addrObj.landmark || "";
                    if (addrObj.latitude && addrObj.longitude) {
                        lastGpsMeta = { source: `Saved (${addrObj.label || "Address"})` };
                        setModalCoordinates(addrObj.latitude, addrObj.longitude, false, false, { gpsMeta: lastGpsMeta });
                    } else {
                        if (locLatInput) locLatInput.value = "";
                        if (locLngInput) locLngInput.value = "";
                        updateDistancePill(null, null);
                        updateDebugBox(null, null, null);
                    }
                    if (locSaveAccountChk) {
                        locSaveAccountChk.checked = true;
                        if (locAccountExtra) locAccountExtra.style.display = "grid";
                    }
                    const nameEl = document.getElementById("tc-loc-acc-name");
                    const phoneEl = document.getElementById("tc-loc-acc-phone");
                    if (nameEl) nameEl.value = addrObj.full_name || "";
                    if (phoneEl) phoneEl.value = addrObj.phone || "";
                    setLocStatus(`Editing saved address (${addrObj.label}). Review and save below.`, "active");
                    return;
                }

                if (defBtn) {
                    const addrId = Number(defBtn.dataset.addressId);
                    try {
                        const res = await fetch(`/api/customer/addresses/${addrId}/set-default/`, {
                            method: "POST",
                            headers: { "X-CSRFToken": getCookieValue("csrftoken") },
                            credentials: "same-origin",
                        });
                        if (!res.ok) {
                            const errData = await res.json().catch(() => ({}));
                            setLocStatus(errData.error || "Could not update default address.", "error");
                            return;
                        }
                        setBottomFeedback("Default saved address updated.", "success");
                        setLocStatus("Default saved address updated.", "active");
                        loadSavedAddressesIntoModal();
                    } catch (err) {
                        setLocStatus("Network error while updating default address.", "error");
                    }
                    return;
                }

                if (delBtn) {
                    const addrId = Number(delBtn.dataset.addressId);
                    try {
                        const res = await fetch(`/api/customer/addresses/${addrId}/`, {
                            method: "DELETE",
                            headers: { "X-CSRFToken": getCookieValue("csrftoken") },
                            credentials: "same-origin",
                        });
                        if (!res.ok) {
                            const errData = await res.json().catch(() => ({}));
                            setLocStatus(errData.error || "Could not delete saved address.", "error");
                            return;
                        }
                        if (locEditIdInput && Number(locEditIdInput.value) === addrId) {
                            locEditIdInput.value = "";
                        }
                        setBottomFeedback("Saved address deleted.", "success");
                        setLocStatus("Saved address deleted.", "active");
                        loadSavedAddressesIntoModal();
                    } catch (err) {
                        setLocStatus("Network error while deleting address.", "error");
                    }
                    return;
                }

                if (useBtn) {
                    const addrId = Number(useBtn.dataset.addressId);
                    try {
                        const res = await fetch("/api/location/select/", {
                            method: "POST",
                            credentials: "same-origin",
                            headers: {
                                "Content-Type": "application/json",
                                "X-CSRFToken": getCookieValue("csrftoken"),
                            },
                            body: JSON.stringify({ address_id: addrId }),
                        });
                        const data = await res.json().catch(() => ({}));
                        if (!res.ok || !data.success) {
                            showRestrictionBox(data.error || "Sorry! TipsyCart currently delivers only in selected areas of Kanpur.");
                            setLocStatus(data.error || "Location unavailable for delivery.", "error");
                            return;
                        }
                        hideRestrictionBox();
                        if (data.location) {
                            window.TIPSYCART_SELECTED_LOCATION = data.location;
                            if (locLatInput) locLatInput.value = data.location.latitude ? String(data.location.latitude) : "";
                            if (locLngInput) locLngInput.value = data.location.longitude ? String(data.location.longitude) : "";
                            if (locCityInput && data.location.city) locCityInput.value = data.location.city;
                            if (locStateInput && data.location.state) locStateInput.value = data.location.state;
                            if (locPinInput && data.location.pincode) locPinInput.value = data.location.pincode;
                            if (locHouseInput) locHouseInput.value = "";
                            if (locAddrInput && data.location.address_line) locAddrInput.value = data.location.address_line;
                            if (locLandmarkInput) locLandmarkInput.value = data.location.landmark || "";
                            if (data.location.latitude && data.location.longitude) {
                                lastGpsMeta = { source: `Saved (${data.location.label || "Address"})` };
                                setModalCoordinates(data.location.latitude, data.location.longitude, false, false, { gpsMeta: lastGpsMeta });
                            } else {
                                updateDistancePill(null, null);
                                updateDebugBox(null, null, null);
                            }
                            markLocationSelectedLocally(data.location);
                            loadSavedAddressesIntoModal();
                        }
                        syncAllLocationLabels(data.location ? data.location.display : "Kanpur, UP");
                        closeLocationModal(false);
                        window.dispatchEvent(new CustomEvent("tipsy:locationUpdated", { detail: data.location }));
                    } catch (err) {
                        console.warn("Location select error:", err);
                        setLocStatus("Network error while selecting saved address.", "error");
                    }
                }
            });
        }

        function handleReviewLocationStep(e) {
            if (e) e.preventDefault();
            setBottomFeedback("", "");
            const cityVal = (locCityInput?.value || "").trim() || "Kanpur";
            if (locCityInput && !locCityInput.value.trim()) locCityInput.value = cityVal;
            const stateVal = (locStateInput?.value || "").trim() || "Uttar Pradesh";
            if (locStateInput && !locStateInput.value.trim()) locStateInput.value = stateVal;
            const pincodeVal = (locPinInput?.value || "").trim();
            const houseVal = (locHouseInput?.value || "").trim();
            const streetVal = (locAddrInput?.value || "").trim();
            const addrVal = combineHouseAndStreet(houseVal, streetVal);
            const landmarkVal = (locLandmarkInput?.value || "").trim();

            const latVal = (locLatInput?.value || "").trim();
            const lngVal = (locLngInput?.value || "").trim();
            const hasPin = Boolean(latVal && lngVal && Number.isFinite(Number(latVal)) && Number.isFinite(Number(lngVal)));
            if (!/^[0-9]{6}$/.test(pincodeVal)) {
                setLocStatus("Please enter a valid 6-digit PIN code.", "error");
                if (locPinInput) locPinInput.focus();
                return;
            }
            if (!hasPin) {
                if (!isKanpurCityText(cityVal) || !isKanpurPincode(pincodeVal)) {
                    showRestrictionBox("Sorry! TipsyCart currently delivers only in selected areas of Kanpur (6-digit PIN starting with 208).");
                    setLocStatus("Enter a Kanpur address with a valid 208xxx PIN code, or tap Use Current Location.", "error");
                    if (locPinInput) locPinInput.focus();
                    return;
                }
                if (!addrVal) {
                    setLocStatus("Please enter your House / Flat / Street / Area for manual delivery.", "error");
                    if (locHouseInput && !houseVal) locHouseInput.focus();
                    else if (locAddrInput) locAddrInput.focus();
                    return;
                }
            }
            if (locSaveAccountChk && locSaveAccountChk.checked) {
                const accName = (document.getElementById("tc-loc-acc-name")?.value || "").trim();
                const accPhone = (document.getElementById("tc-loc-acc-phone")?.value || "").replace(/\D/g, "");
                const accPhoneEl = document.getElementById("tc-loc-acc-phone");
                if (accPhoneEl && accPhone) accPhoneEl.value = accPhone.slice(-10);
                if (!accName || !/^[0-9]{10}$/.test(accPhone.slice(-10)) || !addrVal || !stateVal) {
                    setLocStatus("Full name, 10-digit mobile number, state, and house/street address are required to save an address.", "error");
                    return;
                }
            }
            const distKm = hasPin ? calcDistanceKmToStore(latVal, lngVal) : null;
            if (distKm !== null && distKm > DELIVERY_RADIUS_KM) {
                showRestrictionBox(`Selected location (${Number(latVal).toFixed(5)}, ${Number(lngVal).toFixed(5)}) is ${distKm} km from Geeta Nagar store (limit: ${DELIVERY_RADIUS_KM} km). Please select a Kanpur address within 10 km.`);
                setLocStatus(`Delivery unavailable at ${distKm} km from Geeta Nagar store.`, "error");
                return;
            }
            hideRestrictionBox();
            const nearText = landmarkVal ? (/^near\s+/i.test(landmarkVal) ? landmarkVal : `Near ${landmarkVal}`) : "";
            if (locConfirmCityInput) locConfirmCityInput.value = cityVal;
            if (locConfirmStateInput) locConfirmStateInput.value = stateVal;
            if (locConfirmPinInput) locConfirmPinInput.value = pincodeVal;
            if (locConfirmAddrInput) {
                locConfirmAddrInput.value = nearText ? `${addrVal}${addrVal ? ", " : ""}${nearText}` : addrVal;
            }
            if (locConfirmSummary) {
                const distMsg = distKm !== null
                    ? `📍 ${distKm} km from Geeta Nagar store (Serviceable)`
                    : `📍 Manual Kanpur Delivery (PIN ${escapeHtml(pincodeVal)})`;
                const coordNote = hasPin
                    ? `Coords: ${escapeHtml(latVal)}, ${escapeHtml(lngVal)} — verify address or PIN below and tap Save & Continue.`
                    : `No GPS coordinates attached — manual Kanpur address verified by PIN.`;
                locConfirmSummary.innerHTML =
                    `<div style="font-size:12px;color:#0f766e;font-weight:700;">${distMsg}</div>` +
                    `<div style="font-size:11px;color:#475569;margin-top:2px;">${coordNote}</div>`;
            }
            setLocStatus("Review your delivery details below and tap Save & Continue.", "active");
            showConfirmStep(true);
        }

        if (locManualForm) {
            locManualForm.addEventListener("submit", handleReviewLocationStep);
        }
        if (locReviewBtn && locManualForm) {
            locReviewBtn.addEventListener("click", (e) => {
                // Ensure Review step opens reliably even on browsers where submit is suppressed inside scrolling modals
                if (e && e.target && locManualForm) {
                    e.preventDefault();
                    handleReviewLocationStep(e);
                }
            });
        }

        if (locConfirmBack) {
            locConfirmBack.addEventListener("click", () => {
                if (locConfirmCityInput && locCityInput) locCityInput.value = locConfirmCityInput.value.trim() || "Kanpur";
                if (locConfirmStateInput && locStateInput) locStateInput.value = locConfirmStateInput.value.trim() || "Uttar Pradesh";
                if (locConfirmPinInput && locPinInput) locPinInput.value = locConfirmPinInput.value.trim();
                if (locConfirmAddrInput && locAddrInput) {
                    locAddrInput.value = locConfirmAddrInput.value.trim();
                    if (locHouseInput) locHouseInput.value = "";
                }
                setBottomFeedback("", "");
                showConfirmStep(false);
            });
        }

        if (locConfirmSave) {
            locConfirmSave.addEventListener("click", async () => {
                if (isConfirmSaving) return;
                const cityVal = (locConfirmCityInput?.value || locCityInput?.value || "Kanpur").trim() || "Kanpur";
                const stateVal = (locConfirmStateInput?.value || locStateInput?.value || "Uttar Pradesh").trim() || "Uttar Pradesh";
                const pincodeVal = (locConfirmPinInput?.value || locPinInput?.value || "").trim();
                const addrVal = (locConfirmAddrInput?.value || combineHouseAndStreet(locHouseInput?.value, locAddrInput?.value) || "").trim();
                const latVal = (locLatInput?.value || "").trim();
                const lngVal = (locLngInput?.value || "").trim();
                const editId = (locEditIdInput?.value || "").trim();

                if (!/^[0-9]{6}$/.test(pincodeVal)) {
                    setLocStatus("Please enter a valid 6-digit PIN code.", "error");
                    if (locConfirmPinInput) locConfirmPinInput.focus();
                    return;
                }
                if (window.TIPSYCART_IS_AUTHENTICATED && locSaveAccountChk && locSaveAccountChk.checked && !addrVal) {
                    setLocStatus("House No. / Street / Area is required to save this address.", "error");
                    if (locConfirmAddrInput) locConfirmAddrInput.focus();
                    return;
                }

                isConfirmSaving = true;
                locConfirmSave.disabled = true;
                locConfirmSave.textContent = "⏳ Saving Location...";
                setBottomFeedback("", "");

                if (locCityInput) locCityInput.value = cityVal;
                if (locStateInput) locStateInput.value = stateVal;
                if (locPinInput) locPinInput.value = pincodeVal;
                if (locAddrInput) locAddrInput.value = addrVal;
                if (locHouseInput) locHouseInput.value = "";

                try {
                    let savedAddrId = null;
                    if (window.TIPSYCART_IS_AUTHENTICATED && locSaveAccountChk && locSaveAccountChk.checked) {
                        const accName = (document.getElementById("tc-loc-acc-name")?.value || "").trim();
                        const accPhone = (document.getElementById("tc-loc-acc-phone")?.value || "").replace(/\D/g, "").slice(-10);
                        const accLabel = (locAccLabelInput?.value || "Home").trim();
                        const addrPayload = {
                            label: ["Home", "Work", "Other"].includes(accLabel) ? accLabel : "Home",
                            full_name: accName,
                            phone: accPhone,
                            address_line: addrVal,
                            landmark: (locLandmarkInput?.value || "").trim(),
                            city: cityVal,
                            state: stateVal,
                            pincode: pincodeVal,
                            is_default: locAccDefaultChk ? Boolean(locAccDefaultChk.checked) : false,
                            latitude: latVal || null,
                            longitude: lngVal || null,
                        };
                        const addrUrl = editId ? `/api/customer/addresses/${editId}/` : "/api/customer/addresses/";
                        const addrMethod = editId ? "PATCH" : "POST";
                        const aRes = await fetch(addrUrl, {
                            method: addrMethod,
                            credentials: "same-origin",
                            headers: {
                                "Content-Type": "application/json",
                                "X-CSRFToken": getCookieValue("csrftoken"),
                            },
                            body: JSON.stringify(addrPayload),
                        });
                        const aData = await aRes.json().catch(() => ({}));
                        if (!aRes.ok || !aData.success) {
                            setLocStatus(aData.error || `Could not save address to your account (HTTP ${aRes.status}).`, "error");
                            showConfirmStep(false);
                            return;
                        }
                        savedAddrId = aData.address?.id || null;
                        if (locEditIdInput) locEditIdInput.value = "";
                        await loadSavedAddressesIntoModal();
                    }

                    const res = await fetch("/api/location/select/", {
                        method: "POST",
                        credentials: "same-origin",
                        headers: {
                            "Content-Type": "application/json",
                            "X-CSRFToken": getCookieValue("csrftoken"),
                        },
                        body: JSON.stringify(
                            savedAddrId
                                ? { address_id: savedAddrId }
                                : {
                                      city: cityVal,
                                      state: stateVal,
                                      pincode: pincodeVal,
                                      address_line: addrVal,
                                      landmark: (locLandmarkInput?.value || "").trim(),
                                      latitude: latVal || null,
                                      longitude: lngVal || null,
                                  }
                        ),
                    });
                    const data = await res.json().catch(() => ({}));
                    if (!res.ok || !data.success) {
                        if (data && data.serviceable === false) {
                            showRestrictionBox(data.error || "Sorry! TipsyCart currently delivers only in selected areas of Kanpur.");
                        }
                        setLocStatus(data.error || `Could not save delivery location (HTTP ${res.status}).`, "error");
                        showConfirmStep(false);
                        return;
                    }
                    hideRestrictionBox();
                    window.TIPSYCART_SELECTED_LOCATION = data.location;
                    markLocationSelectedLocally(data.location);
                    syncAllLocationLabels(data.location ? data.location.display : cityVal);
                    setBottomFeedback("Delivery location saved!", "success");
                    setLocStatus("Delivery location updated successfully.", "active");
                    if (locSaveAccountChk) locSaveAccountChk.checked = false;
                    if (locAccountExtra) locAccountExtra.style.display = "none";
                    closeLocationModal(false);
                    showConfirmStep(false);
                    window.dispatchEvent(new CustomEvent("tipsy:locationUpdated", { detail: data.location }));
                } catch (err) {
                    setLocStatus("Network error while saving location. Please try again.", "error");
                    showConfirmStep(false);
                } finally {
                    isConfirmSaving = false;
                    locConfirmSave.disabled = false;
                    locConfirmSave.textContent = "Save & Continue";
                }
            });
        }
    }

    // ========================================================
    // NATIVE WEB SHARE API WITH WHATSAPP FALLBACK
    // ========================================================
    window.shareTipsyCartPage = async function (options) {
        const opts = options || {};
        const canonicalEl = document.querySelector('link[rel="canonical"]');
        const shareUrl = String(opts.url || (canonicalEl && canonicalEl.href) || window.location.href || "https://tipsycart.in/").trim();
        const shareTitle = String(opts.title || document.title || "TipsyCart — Online Shopping in Kanpur").trim();
        const shareText = String(opts.text || "Shop groceries, daily essentials & more on TipsyCart:").trim();
        const whatsappMessage = `${shareText} ${shareUrl}`.trim();

        if (typeof navigator !== "undefined" && typeof navigator.share === "function") {
            try {
                await navigator.share({
                    title: shareTitle,
                    text: shareText,
                    url: shareUrl
                });
                return;
            } catch (err) {
                if (err && err.name === "AbortError") {
                    return;
                }
            }
        }

        const waUrl = `https://wa.me/?text=${encodeURIComponent(whatsappMessage)}`;
        window.open(waUrl, "_blank", "noopener,noreferrer");
    };

    document.addEventListener("click", function (event) {
        const btn = event.target.closest("[data-tc-share-btn]");
        if (!btn) return;
        event.preventDefault();
        window.shareTipsyCartPage({
            title: btn.getAttribute("data-share-title") || "",
            text: btn.getAttribute("data-share-text") || "",
            url: btn.getAttribute("data-share-url") || ""
        });
    });
});
