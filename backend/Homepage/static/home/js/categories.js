document.addEventListener("DOMContentLoaded", () => {
    const currentPath = window.location.pathname;
    document.querySelectorAll("nav a").forEach((link) => {
        if (link.pathname === currentPath) {
            link.setAttribute("aria-current", "page");
        }
    });

    const dataEl = document.getElementById("tc-categories-drilldown-json");
    const drilldown = document.getElementById("tc-category-drilldown");
    const catGrid = document.getElementById("tc-home-category-grid");
    if (!dataEl || !drilldown || !catGrid) {
        return;
    }

    let categoriesData = [];
    try {
        categoriesData = JSON.parse(dataEl.textContent || "[]");
    } catch {
        categoriesData = [];
    }

    const backBtn = document.getElementById("tc-drilldown-back");
    const shopAllLink = document.getElementById("tc-drilldown-shop-all");
    const bannerImg = document.getElementById("tc-drilldown-img");
    const bannerTitle = document.getElementById("tc-drilldown-title");
    const bannerDesc = document.getElementById("tc-drilldown-desc");
    const subCount = document.getElementById("tc-drilldown-sub-count");
    const subGrid = document.getElementById("tc-drilldown-sub-grid");
    const productsWrap = document.getElementById("tc-drilldown-products-wrap");
    const productsTitle = document.getElementById("tc-drilldown-products-title");
    const subShopLink = document.getElementById("tc-drilldown-sub-shop-link");
    const productsGrid = document.getElementById("tc-drilldown-products-grid");

    function escapeHtml(str) {
        return String(str || "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;");
    }

    async function loadSubcategoryProducts(cat, sub) {
        if (!productsWrap || !productsGrid || !productsTitle || !subShopLink) return;
        productsWrap.hidden = false;
        productsTitle.textContent = `${sub.name} Products`;
        subShopLink.href = `/shop/?category=${encodeURIComponent(cat.slug)}&subcategory=${encodeURIComponent(sub.slug.toLowerCase())}`;
        productsGrid.innerHTML = `<p class="tc-drilldown-loading">Loading ${escapeHtml(sub.name)} products...</p>`;

        try {
            const url = `/orders/api/products/?category=${encodeURIComponent(cat.slug)}&subcategory=${encodeURIComponent(sub.slug)}`;
            const resp = await fetch(url);
            const payload = await resp.json();
            const items = Array.isArray(payload.products) ? payload.products : [];
            if (items.length === 0) {
                productsGrid.innerHTML = `<p class="tc-drilldown-loading">No products found in ${escapeHtml(sub.name)}.</p>`;
                return;
            }
            productsGrid.innerHTML = items
                .slice(0, 24)
                .map((p) => {
                    const img = escapeHtml(p.image_url || "/static/home/images/cat-plastic-items.jpg");
                    const inStock = p.is_available && Number(p.stock) > 0;
                    return `
                        <a href="/product/${p.id}/" class="tc-drilldown-product-card">
                            <div class="tc-drilldown-product-img-wrap">
                                <img src="${img}" alt="${escapeHtml(p.name)}" loading="lazy">
                            </div>
                            <div class="tc-drilldown-product-name">${escapeHtml(p.name)}</div>
                            <div class="tc-drilldown-product-meta">
                                <span class="tc-drilldown-product-price">₹${escapeHtml(p.price)}</span>
                                <span class="tc-drilldown-stock-pill ${inStock ? "in" : "out"}">${inStock ? "In Stock" : "Out of Stock"}</span>
                            </div>
                        </a>
                    `;
                })
                .join("");
        } catch {
            productsGrid.innerHTML = `<p class="tc-drilldown-loading">Could not load products right now.</p>`;
        }
    }

    function openParentCategory(cat) {
        if (!cat || !Array.isArray(cat.subcategories) || cat.subcategories.length === 0) {
            return false;
        }
        catGrid.hidden = true;
        drilldown.hidden = false;
        if (productsWrap) productsWrap.hidden = true;
        if (bannerImg) {
            bannerImg.src = cat.image_url || "/static/home/images/cat-plastic-items.jpg";
            bannerImg.alt = cat.name;
        }
        if (bannerTitle) bannerTitle.textContent = cat.name;
        if (bannerDesc) bannerDesc.textContent = cat.description;
        if (shopAllLink) shopAllLink.href = `/shop/?category=${encodeURIComponent(cat.slug)}`;
        if (subCount) subCount.textContent = `${cat.subcategories.length} subcategories`;

        if (subGrid) {
            subGrid.innerHTML = cat.subcategories
                .map((sub) => {
                    const subImg = escapeHtml(sub.image_url || cat.image_url || "/static/home/images/cat-plastic-items.jpg");
                    return `
                        <button type="button" class="tc-drilldown-sub-card" data-sub-id="${sub.id}">
                            <img src="${subImg}" alt="${escapeHtml(sub.name)}" loading="lazy">
                            <span>${escapeHtml(sub.name)}</span>
                        </button>
                    `;
                })
                .join("");

            subGrid.querySelectorAll(".tc-drilldown-sub-card").forEach((btn) => {
                btn.addEventListener("click", () => {
                    subGrid.querySelectorAll(".tc-drilldown-sub-card").forEach((b) => b.classList.remove("active"));
                    btn.classList.add("active");
                    const subId = Number(btn.getAttribute("data-sub-id"));
                    const matchedSub = cat.subcategories.find((s) => s.id === subId);
                    if (matchedSub) {
                        void loadSubcategoryProducts(cat, matchedSub);
                    }
                });
            });
        }
        return true;
    }

    if (backBtn) {
        backBtn.addEventListener("click", () => {
            drilldown.hidden = true;
            catGrid.hidden = false;
            if (productsWrap) productsWrap.hidden = true;
        });
    }

    catGrid.querySelectorAll("[data-select-cat]").forEach((anchor) => {
        anchor.addEventListener("click", (evt) => {
            const catId = Number(anchor.getAttribute("data-select-cat"));
            const cat = categoriesData.find((c) => c.id === catId);
            if (cat && cat.subcategories && cat.subcategories.length > 0) {
                evt.preventDefault();
                openParentCategory(cat);
                drilldown.scrollIntoView({ behavior: "smooth", block: "start" });
            }
        });
    });
});
