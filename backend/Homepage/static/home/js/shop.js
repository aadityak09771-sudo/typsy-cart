
"use strict";

document.addEventListener("DOMContentLoaded", () => {
    const get = (id) => document.getElementById(id);

    // Shop elements
    const searchInput = get("search-input");
    const categoryFilter = get("category-filter");
    const sortFilter = get("sort-filter");
    const productGrid = get("product-grid");
    const emptyMessage = get("empty-message");
    const resultsCount = get("results-count");
    const subcategoryFilterContainer = get("subcategory-filter-container");
    const subcategoryFilterBar = get("subcategory-filter-bar");
    const subcategoryFilterLabel = get("subcat-filter-label");

    // Cart elements
    const cartPanel = get("cart-panel");
    const cartItems = get("cart-items");
    const cartTotal = get("cart-total");
    const cartCount = get("cart-count");
    const closeCart = get("close-cart");
    const clearCartButton = get("clear-cart");

    // Checkout elements
    const openCheckoutButton = get("open-checkout");
    const checkoutSection = get("checkout-section");
    const checkoutForm = get("checkout-form");
    const checkoutMessage = get("checkout-message");
    const placeOrderButton = get("place-order-button");
    const cancelCheckoutButton = get("cancel-checkout");
    const orderSuccess = get("order-success");
    const orderSuccessMessage = get("order-success-message");
    const continueShoppingButton = get("continue-shopping");

    // Existing storage and backend URLs are preserved.
    const CART_STORAGE_KEY = "tipsy_cart_website_guest_v1";
    const PRODUCTS_URL = "/orders/products/";
    const GUEST_CHECKOUT_URL = "/orders/checkout/guest-order/";

    if (!productGrid || !searchInput || !sortFilter) {
        console.error("Tipsy Cart: Required Shop HTML elements are missing.");
        return;
    }

    const isSSRPage = productGrid.dataset.ssrReady === "true";
    let products = [];
    let cart = loadSavedCart();
    let busy = false;
    let currentSubcategory = productGrid.dataset.selectedSubcategory || "all";
    let currentPage = 1;
    let pendingRestoreScrollY = null;

    function saveShopState() {
        // Native browser GET navigation preserves Back/Forward history without sessionStorage overrides.
    }
    window.saveShopNavState = saveShopState;

    // --------------------------------
    // Safe helpers
    // --------------------------------

    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, char => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[char]);
    }

    function safeImageURL(value) {
        if (!value) return "";

        try {
            const url = new URL(String(value), window.location.origin);

            if (url.protocol !== "http:" && url.protocol !== "https:") {
                return "";
            }

            return url.href;
        } catch {
            return "";
        }
    }

    function formatPrice(value) {
        const price = Number(value);

        return Number.isFinite(price) && price >= 0
            ? price.toFixed(2)
            : "0.00";
    }

    function formatCurrency(value) {
        const price = Number(value);
        if (!Number.isFinite(price) || price < 0) return "0";
        return price % 1 === 0 ? price.toFixed(0) : price.toFixed(2);
    }

    function formatUnit(val, unit) {
        if (!val && !unit) return "";
        const num = Number(val);
        let strVal = "";
        if (Number.isFinite(num) && num > 0) {
            strVal = num % 1 === 0 ? num.toFixed(0) : num.toFixed(2).replace(/\.?0+$/, "");
        } else if (val) {
            strVal = String(val);
        }
        return [strVal, unit].filter(Boolean).join(" ");
    }

    function getCategoryFallbackImage(category) {
        const cat = (category || "").toLowerCase();
        if (cat.includes("grocer")) {
            return "/static/home/images/cat-groceries.jpg";
        }
        if (cat.includes("period")) {
            return "/static/home/images/cat-period-care.jpg";
        }
        if (cat.includes("safety")) {
            return "/static/home/images/cat-personal-safety.jpg";
        }
        if (cat.includes("personal")) {
            return "/static/home/images/cat-personal-care.jpg";
        }
        if (cat.includes("plastic")) {
            return "/static/home/images/cat-plastic-items.jpg";
        }
        return "/static/home/images/cat-daily-essentials.jpg";
    }

    function renderProductPriceHTML(product) {
        if (product.is_variable && product.min_price && product.max_price) {
            const minP = Number(product.min_price);
            const maxP = Number(product.max_price);
            if (minP < maxP) {
                return `
                    <div class="tc-price-wrap">
                        <div class="tc-price-row">
                            <span class="tc-price-current">₹${formatCurrency(minP)} – ₹${formatCurrency(maxP)}</span>
                        </div>
                        <small style="color:#64748b; font-size:12px; font-weight:600;">Multiple options available</small>
                    </div>
                `;
            }
        }

        const finalPrice = Math.max(0, Number(product.price) || 0);
        const originalPrice = Number(product.original_price);
        const isDiscountEnabled = Boolean(
            product.discount_enabled === true ||
            product.discount_enabled === "true" ||
            product.discount_enabled === 1 ||
            (Number.isFinite(originalPrice) && originalPrice > finalPrice)
        );

        const hasValidDiscount = isDiscountEnabled &&
            Number.isFinite(originalPrice) &&
            originalPrice > finalPrice &&
            finalPrice > 0;

        if (!hasValidDiscount) {
            return `
                <div class="tc-price-wrap">
                    <div class="tc-price-row">
                        <span class="tc-price-current">₹${formatCurrency(finalPrice)}</span>
                    </div>
                </div>
            `;
        }

        const savings = Math.max(0, Number(product.savings_amount) || (originalPrice - finalPrice));
        let discountPct = Number(product.discount_percentage);
        if (!Number.isFinite(discountPct) || discountPct <= 0) {
            discountPct = Math.round(((originalPrice - finalPrice) / originalPrice) * 100);
        }
        discountPct = Math.min(99, Math.max(1, Math.round(discountPct)));

        return `
            <div class="tc-price-wrap has-discount">
                <div class="tc-price-row">
                    <span class="tc-price-current">₹${formatCurrency(finalPrice)}</span>
                    <span class="tc-price-original">₹${formatCurrency(originalPrice)}</span>
                    <span class="tc-price-discount">${discountPct}% OFF</span>
                </div>
                <div class="tc-price-savings">You save ₹${formatCurrency(savings)}</div>
            </div>
        `;
    }

    function loadSavedCart() {
        try {
            const saved = JSON.parse(
                localStorage.getItem(CART_STORAGE_KEY) || "[]"
            );

            if (!Array.isArray(saved)) return [];

            return saved
                .filter(item =>
                    Number.isInteger(Number(item.id)) &&
                    Number(item.id) > 0 &&
                    Number.isInteger(Number(item.quantity)) &&
                    Number(item.quantity) > 0 &&
                    Number(item.quantity) <= 100
                )
                .map(item => ({
                    id: Number(item.id),
                    name: String(item.name || "Product"),
                    price: Math.max(0, Number(item.price) || 0),
                    quantity: Number(item.quantity)
                }));
        } catch (error) {
            console.warn("Saved cart could not be loaded:", error);
            return [];
        }
    }

    function saveCart() {
        try {
            localStorage.setItem(
                CART_STORAGE_KEY,
                JSON.stringify(cart)
            );
        } catch (error) {
            console.error("Cart could not be saved:", error);
            alert("Cart save nahi ho paya. Browser storage check karein.");
        }
    }

    async function requestJSON(url, options = {}) {
        const response = await fetch(url, {
            credentials: "same-origin",
            ...options,
            headers: {
                ...(options.body
                    ? { "Content-Type": "application/json" }
                    : {}),
                ...options.headers
            }
        });

        const contentType = response.headers.get("content-type") || "";

        if (!contentType.toLowerCase().includes("application/json")) {
            throw new Error(
                `Server se valid JSON response nahi mila (HTTP ${response.status}).`
            );
        }

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.error || `Request failed (${response.status}).`
            );
        }

        return data;
    }

    async function postJSON(url, payload) {
        return requestJSON(url, {
            method: "POST",
            body: JSON.stringify(payload)
        });
    }

    // --------------------------------
    // Category handling
    // --------------------------------

    function categorySlug(category) {
        const value = String(category || "")
            .trim()
            .toLowerCase()
            .replace(/[_\s]+/g, "-");

        if (
            ["personal-care", "personalcare"].includes(value)
        ) {
            return "personal-care";
        }

        if (
            ["daily-essentials", "dailyessential"].includes(value)
        ) {
            return "daily-essentials";
        }

        if (value === "groceries" || value === "grocery") {
            return "groceries";
        }

        if (value === "period-care") {
            return "period-care";
        }

        return value || "other";
    }

    function matchesCategory(product, selectedCategory) {
        if (selectedCategory === "all") return true;

        const category = product.categorySlug;

        const subcategory = String(product.subcategory || "")
            .toLowerCase()
            .replace(/[_-]+/g, " ");

        const name = String(product.name || "").toLowerCase();

        if (selectedCategory === "period-care") {
            return (
                category === "period-care" ||
                subcategory.includes("period") ||
                subcategory.includes("menstrual") ||
                subcategory.includes("sanitary") ||
                name.includes("sanitary") ||
                name.includes("menstrual") ||
                name.includes("period pad")
            );
        }

        return category === selectedCategory;
    }

    function subcategorySlug(value) {
        return String(value || "")
            .trim()
            .toLowerCase()
            .replace(/&/g, "and")
            .replace(/[^a-z0-9]+/g, "-")
            .replace(/^-+|-+$/g, "");
    }

    function normalizeSubcat(val) {
        return String(val || "")
            .toLowerCase()
            .replace(/and/g, "")
            .replace(/[^a-z0-9]/g, "");
    }

    function matchesSubcategory(product, selectedSubcategory) {
        if (!selectedSubcategory || selectedSubcategory === "all") return true;
        const normSelected = normalizeSubcat(selectedSubcategory);
        const normProduct = normalizeSubcat(product.subcategory);
        return normProduct === normSelected;
    }

    // --------------------------------
    // Floating cart button
    // --------------------------------

    function createCartButtonIfMissing() {
        if (get("cart-toggle")) return;

        const button = document.createElement("button");

        button.id = "cart-toggle";
        button.type = "button";
        button.textContent = "🛒 Cart (0)";
        button.setAttribute("aria-label", "Shopping cart");
        button.setAttribute("aria-controls", "cart-panel");

        document.body.appendChild(button);
    }

    // --------------------------------
    // Load products from Django
    // --------------------------------

    async function loadProducts(options = {}) {
        const showLoading = options.showLoading !== false;

        if (showLoading) {
            productGrid.innerHTML = `
                <div class="loading-products">
                    <span class="loading-spinner"></span>
                    <p>Getting your essentials ready...</p>
                </div>
            `;
        }

        try {
            const data = await requestJSON(PRODUCTS_URL);

            if (!Array.isArray(data.products)) {
                throw new Error("Product list ka format sahi nahi hai.");
            }

            products = data.products.map(product => {
                const galleryImgs = Array.isArray(product.gallery_images) && product.gallery_images.length
                    ? product.gallery_images.map(img => safeImageURL(img)).filter(Boolean)
                    : [safeImageURL(product.image_url)].filter(Boolean);

                return {
                    ...product,
                    id: Number(product.id),
                    price: Math.max(0, Number(product.price) || 0),
                    original_price: Number(product.original_price) || Math.max(0, Number(product.price) || 0),
                    discount_enabled: Boolean(
                        product.discount_enabled === true ||
                        product.discount_enabled === "true" ||
                        product.discount_enabled === 1
                    ),
                    discount_type: String(product.discount_type || "percentage"),
                    discount_value: Number(product.discount_value) || 0,
                    discount_percentage: Number(product.discount_percentage) || 0,
                    savings_amount: Number(product.savings_amount) || 0,
                    stock: Math.max(0, Number(product.stock) || 0),
                    name: String(product.name || "Product"),
                    description: String(product.description || ""),
                    category: String(product.category || ""),
                    subcategory: String(product.subcategory || ""),
                    brand: String(product.brand || ""),
                    image_url: safeImageURL(product.image_url),
                    gallery_images: galleryImgs.length ? galleryImgs : [getCategoryFallbackImage(product.category)],
                    unit_type: product.unit_type || "none",
                    unit: String(product.unit || ""),
                    unit_value: product.unit_value !== undefined && product.unit_value !== null ? String(product.unit_value) : "",
                    unit_selector_label: product.unit_selector_label || "Select Option",
                    is_variable: Boolean(product.is_variable || product.product_type === "variable"),
                    variants: Array.isArray(product.variants) ? product.variants : [],
                    sizes: Array.isArray(product.sizes) ? product.sizes : [],
                    colours: Array.isArray(product.colours) ? product.colours : [],
                    categorySlug: product.category_slug || categorySlug(product.category),
                    subcategorySlug: product.subcategory_slug || subcategorySlug(product.subcategory)
                };
            }).filter(product =>
                Number.isInteger(product.id) && product.id > 0
            );

            // Update existing cart entries using current database data.
            cart = cart
                .filter(item => products.some(p => p.id === item.id))
                .map(item => {
                    const product = products.find(p => p.id === item.id);

                    return {
                        id: product.id,
                        name: product.name,
                        price: product.price,
                        quantity: Math.min(
                            item.quantity,
                            100,
                            product.stock > 0 ? product.stock : item.quantity
                        )
                    };
                });

            saveCart();
            renderSubcategories();
            renderProducts();
            renderCart();

            if (pendingRestoreScrollY && pendingRestoreScrollY > 0) {
                const scrollPos = pendingRestoreScrollY;
                pendingRestoreScrollY = null;
                setTimeout(() => {
                    window.scrollTo({ top: scrollPos, behavior: "instant" });
                }, 100);
            }

            return true;

        } catch (error) {
            console.error("Products load failed:", error);

            if (showLoading || products.length === 0) {
                productGrid.innerHTML = `
                    <div class="loading-products">
                        <p>Products load nahi hue: ${escapeHTML(error.message)}</p>
                        <button type="button" id="retry-products" class="primary-button">
                            Try Again
                        </button>
                    </div>
                `;

                const retryButton = get("retry-products");

                retryButton?.addEventListener("click", () => {
                    loadProducts();
                });
            }

            return false;
        }
    }

    // --------------------------------
    // Subcategory Filtering (Admin Linked)
    // --------------------------------

    function renderSubcategories() {
        if (!subcategoryFilterContainer || !subcategoryFilterBar) return;

        const selectedCategory = categoryFilter.value;

        // Find products matching current category (without subcategory filter)
        const categoryProducts = products.filter(product =>
            matchesCategory(product, selectedCategory)
        );

        // Collect unique subcategories with counts
        const subcatMap = new Map();
        categoryProducts.forEach(product => {
            const sub = String(product.subcategory || "").trim();
            if (sub) {
                subcatMap.set(sub, (subcatMap.get(sub) || 0) + 1);
            }
        });

        if (subcatMap.size === 0) {
            subcategoryFilterContainer.hidden = true;
            currentSubcategory = "all";
            return;
        }

        subcategoryFilterContainer.hidden = false;

        let labelText = "Explore Subcategories:";
        if (selectedCategory === "groceries") {
            labelText = "Groceries Subcategories:";
        } else if (selectedCategory === "daily-essentials") {
            labelText = "Daily Essentials Subcategories:";
        }
        if (subcategoryFilterLabel) {
            subcategoryFilterLabel.textContent = labelText;
        }

        const isAllActive = (currentSubcategory === "all");
        let categoryDisplayTitle = "Items";
        if (selectedCategory === "groceries") categoryDisplayTitle = "Groceries";
        else if (selectedCategory === "daily-essentials") categoryDisplayTitle = "Daily Essentials";
        else if (selectedCategory === "period-care") categoryDisplayTitle = "Period Care";
        else if (selectedCategory === "personal-care") categoryDisplayTitle = "Personal Care";

        let pillsHTML = `
            <button
                type="button"
                class="subcat-pill ${isAllActive ? 'active' : ''}"
                data-subcat="all"
                role="tab"
                aria-selected="${isAllActive}"
            >
                All ${escapeHTML(categoryDisplayTitle)} (${categoryProducts.length})
            </button>
        `;

        subcatMap.forEach((count, subcatName) => {
            const slug = subcategorySlug(subcatName);
            const isActive = (currentSubcategory === slug || currentSubcategory.toLowerCase() === subcatName.toLowerCase());
            pillsHTML += `
                <button
                    type="button"
                    class="subcat-pill ${isActive ? 'active' : ''}"
                    data-subcat="${escapeHTML(slug)}"
                    role="tab"
                    aria-selected="${isActive}"
                >
                    ${escapeHTML(subcatName)} (${count})
                </button>
            `;
        });

        subcategoryFilterBar.innerHTML = pillsHTML;

        subcategoryFilterBar.querySelectorAll(".subcat-pill").forEach(button => {
            button.addEventListener("click", () => {
                currentSubcategory = button.getAttribute("data-subcat") || "all";

                const url = new URL(window.location.href);
                if (currentSubcategory !== "all") {
                    url.searchParams.set("subcategory", currentSubcategory);
                } else {
                    url.searchParams.delete("subcategory");
                }
                window.location.assign(url.toString());
            });
        });
    }

    // --------------------------------
    // Render products
    // --------------------------------

    function isSimilarWord(a, b) {
        if (!a || !b) return false;
        if (a === b) return true;
        if (a.includes(b) || b.includes(a)) return true;
        const al = a.length, bl = b.length;
        if (Math.abs(al - bl) > 2) return false;
        if (al < 3 || bl < 3) return false;
        let prev = [];
        for (let j = 0; j <= bl; j++) prev[j] = j;
        for (let i = 1; i <= al; i++) {
            let curr = [i];
            for (let j = 1; j <= bl; j++) {
                const cost = a[i - 1] === b[j - 1] ? 0 : 1;
                curr[j] = Math.min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost);
            }
            prev = curr;
        }
        return prev[bl] <= (Math.max(al, bl) >= 6 ? 2 : 1);
    }

    function renderProducts() {
        const query = searchInput.value.trim().toLowerCase();
        const selectedCategory = categoryFilter.value;

        let filtered = products.filter(product => {
            const colourNames = Array.isArray(product.colours) ? product.colours.map(c => c.name).join(" ") : "";
            const variantNames = Array.isArray(product.variants) ? product.variants.map(v => v.variant_name || v.title || "").join(" ") : "";
            const searchableText = [
                product.name,
                product.description,
                product.category,
                product.subcategory,
                product.brand,
                colourNames,
                variantNames
            ].join(" ").toLowerCase();

            return (
                searchableText.includes(query) &&
                matchesCategory(product, selectedCategory) &&
                matchesSubcategory(product, currentSubcategory)
            );
        });

        // Typo-tolerant fuzzy matching if exact query returned 0 products
        if (filtered.length === 0 && query.length >= 3) {
            filtered = products.filter(product => {
                if (!matchesCategory(product, selectedCategory)) return false;
                const colourNames = Array.isArray(product.colours) ? product.colours.map(c => c.name).join(" ") : "";
                const tokens = [
                    product.name,
                    product.category,
                    product.subcategory,
                    product.brand,
                    colourNames
                ].join(" ").toLowerCase().split(/[\s,–-]+/);

                const queryWords = query.split(/\s+/).filter(Boolean);
                return queryWords.every(qw => {
                    return tokens.some(tok => isSimilarWord(qw, tok));
                });
            });
        }

        // When browsing 'all' categories, deduplicate identical cross-category items so customers see unique products
        if (selectedCategory === "all") {
            const seen = new Set();
            filtered = filtered.filter(product => {
                const key = `${product.name.trim().toLowerCase()}|${product.brand.trim().toLowerCase()}`;
                if (seen.has(key)) return false;
                seen.add(key);
                return true;
            });
        }

        if (sortFilter.value === "low") {
            filtered.sort((a, b) => a.price - b.price);
        } else if (sortFilter.value === "high") {
            filtered.sort((a, b) => b.price - a.price);
        } else if (sortFilter.value === "name") {
            filtered.sort((a, b) => a.name.localeCompare(b.name));
        }

        const PAGE_SIZE = 24;
        const paginationNav = get("shop-pagination");
        const isDefaultBrowse = !query && (!sortFilter.value || sortFilter.value === "default");
        const pagedProducts = isDefaultBrowse
            ? filtered.slice((currentPage - 1) * PAGE_SIZE, currentPage * PAGE_SIZE)
            : filtered;

        if (paginationNav) {
            paginationNav.hidden = !isDefaultBrowse || filtered.length <= PAGE_SIZE;
        }

        productGrid.innerHTML = pagedProducts.map(product => {
            const fallbackUrl = getCategoryFallbackImage(product.category);
            const images = Array.isArray(product.gallery_images) && product.gallery_images.length
                ? product.gallery_images
                : [product.image_url || fallbackUrl];
            const altText = `${escapeHTML(product.name)}${product.brand ? ` by ${escapeHTML(product.brand)}` : ""} - ${escapeHTML(product.category || "TipsyCart Kanpur")}`;

            const isVariable = Boolean(product.is_variable || product.product_type === "variable");
            const activeVariants = isVariable && Array.isArray(product.variants) ? product.variants : [];
            const hasVariants = activeVariants.length > 0;

            const firstAvailableVariant = activeVariants.find(v => v.is_available && v.stock > 0) || activeVariants[0] || null;
            const selectedVariantId = firstAvailableVariant ? firstAvailableVariant.id : "";
            const currentPrice = firstAvailableVariant ? Number(firstAvailableVariant.price) : product.price;
            const origPrice = firstAvailableVariant ? (Number(firstAvailableVariant.original_price) || currentPrice) : product.original_price;
            const discountPct = firstAvailableVariant ? (firstAvailableVariant.discount_percentage || 0) : product.discount_percentage;
            const inStock = firstAvailableVariant ? (firstAvailableVariant.is_available && firstAvailableVariant.stock > 0) : (product.stock > 0);

            // Unit badge - only show for simple products or variable products without active variant chips
            let unitBadgeHtml = "";
            const unitText = product.pack_size || formatUnit(product.unit_value, product.unit);
            const piecesText = product.pieces_count ? `${product.pieces_count} pcs` : "";
            const packDisplay = [unitText, piecesText].filter(Boolean).join(" • ");
            if (unitText && !(isVariable && hasVariants)) {
                unitBadgeHtml = `<div class="tc-card-unit-badge">${escapeHTML(packDisplay)}</div>`;
            } else if (piecesText) {
                unitBadgeHtml = `<div class="tc-card-unit-badge">${escapeHTML(piecesText)}</div>`;
            }

            // Variant chips
            let variantChipsHtml = "";
            if (isVariable && hasVariants) {
                variantChipsHtml = `
                    <div class="tc-card-variants">
                        ${activeVariants.map((v, i) => {
                            const isSelected = v.id === selectedVariantId;
                            const chipLabel = v.size_name || formatUnit(v.unit_value, v.unit) || v.variant_name || v.title || `Opt ${i+1}`;
                            return `
                                <span
                                    class="tc-variant-chip ${isSelected ? 'active' : ''}"
                                    data-variant-id="${v.id}"
                                    data-price="${formatCurrency(v.price)}"
                                    data-orig-price="${formatCurrency(v.original_price || v.price)}"
                                    data-discount="${v.discount_percentage || 0}"
                                    data-stock="${v.stock}"
                                    data-image="${escapeHTML(v.image_url || '')}"
                                    data-title="${escapeHTML(chipLabel)}"
                                    title="${escapeHTML(v.title || chipLabel)}"
                                >
                                    ${escapeHTML(chipLabel)}
                                </span>
                            `;
                        }).join("")}
                    </div>
                `;
            }

            // Check if query specifically matched any colour of this product
            let matchedColour = null;
            if (query && isVariable && Array.isArray(product.colours)) {
                matchedColour = product.colours.find(c => {
                    const cName = (c.name || "").toLowerCase();
                    return query.includes(cName) || cName.includes(query);
                }) || null;
            }

            const initialColour = matchedColour || null;
            const initialColourName = initialColour ? initialColour.name : "";
            const initialColourImg = (initialColour && initialColour.image_url) ? initialColour.image_url : null;

            // If a specific colour is matched from search, show its photo first
            let displayImages = images;
            if (initialColourImg) {
                displayImages = [initialColourImg, ...images.filter(img => img !== initialColourImg)];
            }

            const initialProductUrl = initialColourName
                ? `/product/${product.id}/?colour=${encodeURIComponent(initialColourName)}`
                : `/product/${product.id}/`;

            // Colours indicator
            let coloursIndicatorHtml = "";
            if (isVariable && Array.isArray(product.colours) && product.colours.length > 0) {
                const maxDots = 7;
                coloursIndicatorHtml = `
                    <div class="product-colours-indicator tc-card-swatches" style="display:flex; align-items:center; gap:6px; margin: 4px 0 6px; flex-wrap:nowrap;">
                        ${product.colours.slice(0, maxDots).map(c => {
                            const isDotActive = initialColour ? (c.id === initialColour.id || c.name === initialColour.name) : false;
                            return `
                                <button
                                    type="button"
                                    class="tc-card-swatch-dot ${isDotActive ? 'active' : ''}"
                                    data-colour-id="${c.id}"
                                    data-colour-name="${escapeHTML(c.name)}"
                                    data-img="${escapeHTML(c.image_url || '')}"
                                    title="${escapeHTML(c.name)}"
                                    aria-label="${escapeHTML(c.name)}"
                                    style="width:15px; height:15px; border-radius:50%; background-color:${escapeHTML(c.color_code || '#000')}; border:${isDotActive ? '2.5px solid #a51655' : '1.5px solid rgba(0,0,0,0.2)'}; padding:0; cursor:pointer; outline:none; transition:transform 0.15s ease, box-shadow 0.15s ease; box-shadow:${isDotActive ? '0 0 0 2px rgba(165,22,85,0.3)' : 'none'};"
                                ></button>
                            `;
                        }).join("")}
                        ${product.colours.length > maxDots ? `<a href="${initialProductUrl}" style="font-size:11px; color:#64748b; font-weight:700; text-decoration:none;" title="View all ${product.colours.length} shades">+${product.colours.length - maxDots}</a>` : ""}
                    </div>
                `;
            }

            // Slider markup - anchor navigates to product details, while arrows & dots only navigate photos
            const wlSet = new Set((window.TIPSYCART_WISHLIST_IDS || []).map(String));
            const isWishlisted = wlSet.has(String(product.id));
            const sliderHtml = `
                <div class="tc-card-slider" data-images="${escapeHTML(JSON.stringify(displayImages))}" data-current-index="0">
                    ${discountPct > 0 ? `<span class="tc-card-discount-badge tc-discount-badge">${discountPct}% OFF</span>` : ""}
                    <button type="button" class="tc-wishlist-btn ${isWishlisted ? "is-wishlisted" : ""}" data-wishlist-product-id="${product.id}" aria-label="Save ${escapeHTML(product.name)} to wishlist" title="Save to Wishlist">${isWishlisted ? "♥" : "♡"}</button>
                    <a href="${initialProductUrl}" class="tc-slider-track" onclick="if(window.saveShopNavState)window.saveShopNavState();" style="cursor:pointer;" title="View ${escapeHTML(product.name)}">
                        <img
                            class="product-image tc-slider-img"
                            src="${escapeHTML(displayImages[0])}"
                            alt="${altText}"
                            width="165"
                            height="165"
                            loading="lazy"
                            onerror="if (this.getAttribute('data-fallback') !== '1') { this.setAttribute('data-fallback', '1'); this.src = '${fallbackUrl}'; this.classList.add('tc-img-fallback'); }"
                        >
                    </a>
                    ${displayImages.length > 1 ? `
                        <button type="button" class="tc-slider-arrow tc-slider-prev" onclick="event.preventDefault(); event.stopPropagation();" aria-label="Previous image">‹</button>
                        <button type="button" class="tc-slider-arrow tc-slider-next" onclick="event.preventDefault(); event.stopPropagation();" aria-label="Next image">›</button>
                        <div class="tc-slider-dots">
                            ${displayImages.map((_, i) => `<span class="tc-slider-dot ${i === 0 ? 'active' : ''}" data-index="${i}" onclick="event.preventDefault(); event.stopPropagation();"></span>`).join("")}
                        </div>
                    ` : ""}
                </div>
            `;

            // Cart quantity
            const currentQty = window.getCartItemQty ? window.getCartItemQty(product.id, selectedVariantId) : 0;
            const actionHtml = `
                <div class="tc-card-action-wrap">
                    ${currentQty > 0 ? `
                        <div class="tc-card-stepper" data-product-id="${product.id}">
                            <button type="button" class="tc-stepper-btn tc-stepper-dec" aria-label="Decrease quantity">−</button>
                            <span class="tc-stepper-qty">${currentQty}</span>
                            <button type="button" class="tc-stepper-btn tc-stepper-inc" aria-label="Increase quantity">+</button>
                        </div>
                    ` : (inStock ? `
                        <button type="button" class="tc-card-add-btn">
                            Add to Cart 🛒
                        </button>
                    ` : `
                        <button type="button" class="tc-card-add-btn disabled" disabled>
                            Out of Stock
                        </button>
                    `)}
                </div>
            `;

            return `
                <article
                    class="product-card"
                    data-card-product-id="${product.id}"
                    data-product-name="${escapeHTML(product.name)}"
                    data-selected-variant-id="${selectedVariantId}"
                    data-is-out-of-stock="${inStock ? 'false' : 'true'}"
                >
                    ${sliderHtml}

                    <div class="product-tag-row" style="margin: 6px 0 3px;">
                        <span class="product-tag-cat">${escapeHTML(product.category || "Essentials")}</span>
                        ${product.subcategory ? `<span class="product-tag-subcat">${escapeHTML(product.subcategory)}</span>` : ""}
                    </div>

                    <h2 style="margin: 4px 0 2px;">
                        <a href="${initialProductUrl}" class="tc-card-link-title" style="color:inherit; text-decoration:none;">
                            ${escapeHTML(product.name)}
                        </a>
                    </h2>

                    ${product.brand
                        ? `<p class="product-brand">${escapeHTML(product.brand)}</p>`
                        : ""}

                    ${unitBadgeHtml}
                    ${variantChipsHtml}
                    ${coloursIndicatorHtml}

                    <div class="product-price">
                        <div class="tc-price-wrap">
                            <div class="tc-price-row">
                                <span class="tc-price-current">₹${formatCurrency(currentPrice)}</span>
                                ${origPrice && origPrice > currentPrice ? `<span class="tc-price-original">₹${formatCurrency(origPrice)}</span>` : ""}
                            </div>
                        </div>
                    </div>

                    ${actionHtml}
                </article>
            `;
        }).join("");

        if (window.syncAllCardSteppers) {
            window.syncAllCardSteppers(productGrid);
        }

        if (resultsCount) {
            resultsCount.textContent =
                `${filtered.length} product(s) found`;
        }

        if (emptyMessage) {
            emptyMessage.hidden = filtered.length > 0;
        }
    }

    // --------------------------------
    // Cart calculations
    // --------------------------------

    function getCartQuantity() {
        return cart.reduce(
            (sum, item) => sum + item.quantity,
            0
        );
    }

    function getCartTotal() {
        return cart.reduce(
            (sum, item) => sum + item.price * item.quantity,
            0
        );
    }

    // --------------------------------
    // Render cart
    // --------------------------------

    function renderCart() {
        const quantity = getCartQuantity();
        const total = getCartTotal();

        const toggle = get("cart-toggle");

        if (toggle) {
            toggle.textContent = `🛒 Cart (${quantity})`;
            toggle.setAttribute(
                "aria-label",
                `Shopping cart, ${quantity} items`
            );
        }

        if (cartCount) {
            cartCount.textContent = quantity;
        }

        if (cartItems) {
            cartItems.innerHTML = cart.length
                ? cart.map(item => `
                    <div class="cart-item">
                        <span>
                            ${escapeHTML(item.name)} × ${item.quantity}
                        </span>

                        <span>
                            ₹${formatPrice(item.price * item.quantity)}

                            <button
                                type="button"
                                data-remove="${item.id}"
                                aria-label="Remove one ${escapeHTML(item.name)}"
                            >−</button>
                        </span>
                    </div>
                `).join("")
                : "<p>Your cart is empty.</p>";
        }

        if (cartTotal) {
            cartTotal.textContent = total.toFixed(2);
        }

        if (openCheckoutButton) {
            openCheckoutButton.disabled = quantity === 0;
        }

        if (clearCartButton) {
            clearCartButton.disabled = quantity === 0;
        }
    }

    // --------------------------------
    // Add to cart
    // --------------------------------

    function addToCart(id, button) {
        if (busy) return;

        const product = products.find(p => p.id === id);

        if (!product || product.stock <= 0) {
            alert("Ye product abhi available nahi hai.");
            return;
        }

        const existing = cart.find(item => item.id === id);
        const currentQuantity = existing ? existing.quantity : 0;

        if (currentQuantity >= product.stock) {
            alert("Is product ka available stock itna hi hai.");
            return;
        }

        if (currentQuantity >= 100) {
            alert("Ek product ke maximum 100 items add kar sakte hain.");
            return;
        }

        if (existing) {
            existing.quantity += 1;
        } else {
            cart.push({
                id: product.id,
                name: product.name,
                price: product.price,
                quantity: 1
            });
        }

        saveCart();
        renderCart();

        // Update Flipkart/Amazon style floating side cart & toast without scrolling the page!
        if (window.updateGlobalCart) {
            window.updateGlobalCart(cart);
        }
        if (window.showCartToast) {
            window.showCartToast(product.name);
        }
        if (window.syncBackendCartAdd) {
            window.syncBackendCartAdd(product.id, 1);
        }

        if (button) {
            const originalText = "Add to Cart";

            button.textContent = "Added ✓";

            window.setTimeout(() => {
                if (button.isConnected && !button.disabled) {
                    button.textContent = originalText;
                }
            }, 1000);
        }
    }

    // --------------------------------
    // Remove from cart
    // --------------------------------

    function removeFromCart(id) {
        const item = cart.find(entry => entry.id === id);

        if (!item) return;

        if (item.quantity > 1) {
            item.quantity -= 1;
        } else {
            cart = cart.filter(entry => entry.id !== id);
        }

        saveCart();
        renderCart();
    }

    // --------------------------------
    // Clear cart
    // --------------------------------

    function clearCart() {
        if (!cart.length) {
            alert("Cart pehle se empty hai.");
            return;
        }

        if (!confirm("Kya aap poora cart clear karna chahte hain?")) {
            return;
        }

        cart = [];
        saveCart();
        renderCart();

        if (checkoutSection) {
            checkoutSection.hidden = true;
        }

        if (checkoutMessage) {
            checkoutMessage.textContent = "";
        }
    }

    // --------------------------------
    // Open checkout
    // --------------------------------

    function openCheckout() {
        if (!cart.length) {
            alert("Bhai, pehle cart mein product add karo.");
            return;
        }

        if (orderSuccess) {
            orderSuccess.hidden = true;
        }

        if (checkoutSection) {
            checkoutSection.hidden = false;

            checkoutSection.scrollIntoView({
                behavior: "smooth",
                block: "start"
            });
        }

        if (checkoutMessage) {
            checkoutMessage.textContent = "";
        }
    }

    // --------------------------------
    // Cancel checkout
    // --------------------------------

    function cancelCheckout() {
        if (checkoutSection) {
            checkoutSection.hidden = true;
        }

        if (checkoutMessage) {
            checkoutMessage.textContent = "";
        }
    }

    // --------------------------------
    // Place order
    // --------------------------------

    async function placeOrder(event) {
        event.preventDefault();

        if (busy) return;

        if (!cart.length) {
            if (checkoutMessage) {
                checkoutMessage.textContent =
                    "Aapka cart empty hai. Pehle product add karein.";
            }
            return;
        }

        if (!checkoutForm || !checkoutForm.reportValidity()) {
            return;
        }

        const formData = new FormData(checkoutForm);

        const payload = {
            full_name: String(formData.get("full_name") || "").trim(),
            phone: String(formData.get("phone") || "").trim(),
            address: String(formData.get("address") || "").trim(),
            city: String(formData.get("city") || "").trim(),
            state: String(formData.get("state") || "").trim(),
            pincode: String(formData.get("pincode") || "").trim(),
            payment_method: "COD",
            items: cart.map(item => ({
                product_id: item.id,
                quantity: item.quantity
            }))
        };

        busy = true;

        if (checkoutMessage) {
            checkoutMessage.textContent =
                "Aapka order place ho raha hai. Kripya wait karein...";
        }

        if (placeOrderButton) {
            placeOrderButton.disabled = true;
            placeOrderButton.textContent = "Placing Order...";
        }

        try {
            const data = await postJSON(
                GUEST_CHECKOUT_URL,
                payload
            );

            if (!data.success || !data.order_id) {
                throw new Error(
                    data.error || "Order confirmation nahi mila."
                );
            }

            // Backend has confirmed order creation.
            // Only now clear the local cart.
            cart = [];
            saveCart();
            renderCart();

            if (checkoutSection) {
                checkoutSection.hidden = true;
            }

            if (cartPanel) {
                cartPanel.hidden = true;
            }

            if (orderSuccessMessage) {
                const orderId = escapeHTML(data.order_id);
                const total = formatPrice(data.total_amount);

                orderSuccessMessage.innerHTML = `
                    <p>Thank you for shopping with Tipsy Cart!</p>
                    <p><strong>Order ID:</strong> #${orderId}</p>
                    <p><strong>Order Total:</strong> ₹${total}</p>
                    <p><strong>Payment:</strong> Cash on Delivery</p>
                    <p><strong>Order Status:</strong> ${escapeHTML(data.status || "Pending")}</p>
                    <p>Our team will process your order shortly.</p>
                `;
            }

            if (orderSuccess) {
                orderSuccess.hidden = false;

                orderSuccess.scrollIntoView({
                    behavior: "smooth",
                    block: "start"
                });
            }

            checkoutForm.reset();

            if (checkoutMessage) {
                checkoutMessage.textContent = "";
            }

            // Refresh products separately.
            // A refresh failure must NOT show "order failed"
            // after the backend has already confirmed the order.
            const refreshed = await loadProducts({
                showLoading: false
            });

            if (!refreshed) {
                console.warn(
                    "Order was successful, but product refresh failed."
                );
            }

        } catch (error) {
            console.error("Guest checkout failed:", error);

            if (checkoutMessage) {
                checkoutMessage.textContent =
                    error.message ||
                    "Order place nahi hua. Dobara try karein.";
            } else {
                alert(error.message || "Order place nahi hua.");
            }

        } finally {
            busy = false;

            if (placeOrderButton) {
                placeOrderButton.disabled = false;
                placeOrderButton.textContent = "Place Order (COD)";
            }
        }
    }

    // --------------------------------
    // Continue shopping
    // --------------------------------

    function continueShopping() {
        if (orderSuccess) {
            orderSuccess.hidden = true;
        }

        if (checkoutSection) {
            checkoutSection.hidden = true;
        }

        if (cartPanel) {
            cartPanel.hidden = true;
        }

        if (checkoutMessage) {
            checkoutMessage.textContent = "";
        }

        productGrid.scrollIntoView({
            behavior: "smooth",
            block: "start"
        });
    }

    // --------------------------------
    // Event listeners
    // --------------------------------

    productGrid.addEventListener("click", event => {
        const button = event.target.closest("[data-add]");

        if (button) {
            addToCart(Number(button.dataset.add), button);
        }
    });

    cartItems?.addEventListener("click", event => {
        const button = event.target.closest("[data-remove]");

        if (button) {
            removeFromCart(Number(button.dataset.remove));
        }
    });

    const toolbarForm = get("shop-toolbar-form");

    function navigateWithToolbarParams() {
        const url = new URL(window.location.href);
        url.searchParams.delete("page");
        url.searchParams.delete("q");

        const queryVal = searchInput ? searchInput.value.trim() : "";
        if (queryVal) {
            url.searchParams.set("search", queryVal);
        } else {
            url.searchParams.delete("search");
        }

        const sortVal = sortFilter ? sortFilter.value : "default";
        if (sortVal && sortVal !== "default") {
            url.searchParams.set("sort", sortVal);
        } else {
            url.searchParams.delete("sort");
        }

        window.location.href = url.toString();
    }

    if (toolbarForm) {
        toolbarForm.addEventListener("submit", event => {
            if (!isSSRPage) return;
            event.preventDefault();
            navigateWithToolbarParams();
        });
    }

    searchInput.addEventListener("input", () => {
        if (isSSRPage) return;
        currentPage = 1;
        renderProducts();
    });

    if (categoryFilter) {
        categoryFilter.addEventListener("change", () => {
            if (isSSRPage) {
                const url = new URL(window.location.origin + "/shop/");
                if (categoryFilter.value && categoryFilter.value !== "all") {
                    url.searchParams.set("category", categoryFilter.value.toLowerCase());
                }
                window.location.href = url.toString();
                return;
            }
            currentSubcategory = "all";
            currentPage = 1;
            renderSubcategories();
            renderProducts();
        });
    }

    sortFilter.addEventListener("change", () => {
        if (isSSRPage) {
            navigateWithToolbarParams();
            return;
        }
        currentPage = 1;
        renderProducts();
    });

    document.addEventListener("click", event => {
        if (event.target.closest("#cart-toggle")) {
            if (window.openCartDrawer) {
                window.openCartDrawer();
            } else if (cartPanel) {
                cartPanel.hidden = !cartPanel.hidden;
            }
        }
    });

    closeCart?.addEventListener("click", () => {
        if (cartPanel) {
            cartPanel.hidden = true;
        }
    });

    clearCartButton?.addEventListener("click", clearCart);
    openCheckoutButton?.addEventListener("click", openCheckout);
    cancelCheckoutButton?.addEventListener("click", cancelCheckout);
    checkoutForm?.addEventListener("submit", placeOrder);
    continueShoppingButton?.addEventListener("click", continueShopping);

    // --------------------------------
    // Synchronize UI controls with URL query parameters (No sessionStorage hijacking)
    // --------------------------------

    const params = new URLSearchParams(window.location.search);
    const requestedCategory = (params.get("category") || "").trim().toLowerCase();
    const requestedSubcategory = (params.get("subcategory") || "").trim().toLowerCase();
    const requestedSearch = params.get("search") || params.get("q") || "";
    const requestedSort = params.get("sort") || "";
    const requestedPageNum = parseInt(params.get("page") || "1", 10);
    if (Number.isFinite(requestedPageNum) && requestedPageNum > 1) {
        currentPage = requestedPageNum;
    }

    if (requestedSearch && searchInput) {
        searchInput.value = requestedSearch;
    }

    if (
        categoryFilter &&
        requestedCategory &&
        [...categoryFilter.options].some(
            option => option.value.toLowerCase() === requestedCategory
        )
    ) {
        categoryFilter.value = requestedCategory;
    }

    if (requestedSubcategory) {
        currentSubcategory = requestedSubcategory;
    }

    if (requestedSort && sortFilter) {
        const sortMap = { "price-low": "low", "price-high": "high" };
        const mappedSort = sortMap[requestedSort] || requestedSort;
        if ([...sortFilter.options].some(opt => opt.value === mappedSort)) {
            sortFilter.value = mappedSort;
        }
    }

    // Listen to unified cart updates and browser Back/Forward bfcache restores
    window.addEventListener("tipsy:cartUpdated", () => {
        cart = loadSavedCart();
        renderCart();
    });

    window.addEventListener("pageshow", () => {
        if (window.syncAllCardSteppers) {
            window.syncAllCardSteppers(productGrid);
        }
    });

    // --------------------------------
    // Start
    // --------------------------------

    createCartButtonIfMissing();
    renderCart();
    if (isSSRPage) {
        try { sessionStorage.removeItem("tipsy_shop_state_v1"); } catch (e) {}
        if (window.syncAllCardSteppers) {
            window.syncAllCardSteppers(productGrid);
        }
    } else {
        loadProducts({ showLoading: true });
    }

    // Horizontal Subcategory Image Slider Controls
    (function setupSubcategoryImageSlider() {
        const slider = document.getElementById("tc-subcat-slider");
        const prevBtn = document.getElementById("tc-subcat-prev");
        const nextBtn = document.getElementById("tc-subcat-next");
        if (!slider) return;

        function updateArrowVisibility() {
            const maxScroll = Math.max(0, slider.scrollWidth - slider.clientWidth);
            if (prevBtn) {
                prevBtn.classList.toggle("is-hidden", maxScroll <= 4 || slider.scrollLeft <= 4);
            }
            if (nextBtn) {
                nextBtn.classList.toggle("is-hidden", maxScroll <= 4 || slider.scrollLeft >= maxScroll - 4);
            }
        }

        function scrollSlider(direction) {
            const step = Math.max(180, Math.round(slider.clientWidth * 0.65));
            slider.scrollBy({
                left: direction * step,
                behavior: "smooth"
            });
        }

        prevBtn?.addEventListener("click", (e) => {
            e.preventDefault();
            scrollSlider(-1);
        });
        nextBtn?.addEventListener("click", (e) => {
            e.preventDefault();
            scrollSlider(1);
        });
        slider.addEventListener("scroll", updateArrowVisibility, { passive: true });
        window.addEventListener("resize", updateArrowVisibility);

        // Keep active subcategory visible inside the horizontal slider without scrolling the page vertically
        const activeCard = slider.querySelector(".tc-subcat-card.active");
        if (activeCard) {
            const targetLeft = activeCard.offsetLeft - (slider.clientWidth - activeCard.offsetWidth) / 2;
            if (Number.isFinite(targetLeft) && targetLeft > 0) {
                slider.scrollLeft = targetLeft;
            }
        }
        updateArrowVisibility();
    })();
});
