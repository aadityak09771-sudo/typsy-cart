(function () {
  "use strict";

  function esc(str) {
    var div = document.createElement("div");
    div.textContent = str == null ? "" : String(str);
    return div.innerHTML;
  }

  /* 1. Storefront-style Portal Catalog Search Bar (Header) */
  function initPortalSearchBar() {
    var input = document.getElementById("tc-portal-search-input");
    var dropdown = document.getElementById("tc-portal-search-dropdown");
    var form = document.getElementById("tc-portal-search-form");
    if (!input || !dropdown) return;

    var searchUrl = input.getAttribute("data-search-url") || "";
    var detailPrefix = input.getAttribute("data-detail-prefix") || "";
    var timer = null;

    function renderResults(items, q) {
      if (!items || !items.length) {
        dropdown.innerHTML = '<div style="padding:12px;font-size:13px;color:#64748b;">No matching products found in catalog. You can safely add this product!</div>';
        dropdown.classList.add("open");
        return;
      }
      var rowsHtml = items.map(function (it) {
        var href = detailPrefix + it.id + "/";
        var catLine = esc(it.category || "Uncategorized") + (it.subcategory ? " &rarr; " + esc(it.subcategory) : "");
        var priceLine = "₹" + esc(it.price);
        if (it.original_price && parseFloat(it.original_price) > parseFloat(it.price)) {
          priceLine += ' <del style="color:#94a3b8;font-weight:400;">₹' + esc(it.original_price) + "</del>";
        }
        return (
          '<a class="tc-ps-item" href="' + esc(href) + '">' +
          '<img src="' + esc(it.image_url || "/static/home/images/tipsycart-logo.png") + '" onerror="this.src=\'/static/home/images/tipsycart-logo.png\';">' +
          '<div class="tc-ps-meta">' +
          '<div class="tc-ps-title">' + esc(it.name) + (it.product_number ? ' <span style="font-weight:500;color:#64748b;font-size:11.5px;">(' + esc(it.product_number) + ')</span>' : "") + '</div>' +
          '<div class="tc-ps-sub">' + catLine + ' • ' + priceLine + ' • Stock: ' + esc(it.stock) + (it.brand ? ' • ' + esc(it.brand) : '') + '</div>' +
          '</div>' +
          '<span class="tc-ps-badge ' + esc(it.approval_status) + '">' + esc(it.approval_label) + '</span>' +
          '</a>'
        );
      }).join("");
      var footerHtml = form
        ? '<button type="button" id="tc-ps-view-all-btn" style="width:100%;padding:9px 12px;border:0;border-top:1px solid #f1f5f9;background:#fff7f9;color:#be185d;font-weight:700;font-size:12.5px;cursor:pointer;text-align:center;">See all catalog results for "' + esc(q || "") + '" &rarr;</button>'
        : "";
      dropdown.innerHTML = rowsHtml + footerHtml;
      var viewAllBtn = document.getElementById("tc-ps-view-all-btn");
      if (viewAllBtn && form) {
        viewAllBtn.addEventListener("click", function () { form.submit(); });
      }
      dropdown.classList.add("open");
    }

    input.addEventListener("input", function () {
      var q = input.value.replace(/\s+/g, " ").trim();
      clearTimeout(timer);
      if (!q || (q.length < 2 && !/^\d+$/.test(q)) || !searchUrl) {
        dropdown.classList.remove("open");
        dropdown.innerHTML = "";
        return;
      }
      timer = setTimeout(function () {
        var sep = searchUrl.indexOf("?") === -1 ? "?" : "&";
        fetch(searchUrl + sep + "q=" + encodeURIComponent(q), { credentials: "same-origin" })
          .then(function (r) {
            if (!r.ok) {
              throw new Error("HTTP " + r.status);
            }
            return r.json();
          })
          .then(function (data) { renderResults(data.products || [], q); })
          .catch(function () {
            dropdown.innerHTML = '<div style="padding:12px;font-size:13px;color:#b91c1c;">Could not load catalog search results right now. Please try again.</div>';
            dropdown.classList.add("open");
          });
      }, 200);
    });

    document.addEventListener("click", function (ev) {
      if (form && !form.parentElement.contains(ev.target)) {
        dropdown.classList.remove("open");
      }
    });
  }

  /* 2. Full Admin-Parity Product Form + Inline Category Proposal + Colour Swatches & Variant Builder */
  function initPortalProductForm() {
    var form = document.getElementById("tc-portal-product-form");
    if (!form) return;

    var catSel = document.getElementById("id_category_ref");
    var subSel = document.getElementById("id_subcategory_ref");

    var mrpIn = document.getElementById("id_original_price");
    var priceIn = document.getElementById("id_price");
    var discChk = document.getElementById("id_discount_enabled");
    var discTypeSel = document.getElementById("id_discount_type");
    var discValIn = document.getElementById("id_discount_value");
    var stockIn = document.getElementById("id_stock");
    var availChk = document.getElementById("id_is_available");
    var prodTypeSel = document.getElementById("id_product_type");
    var foodChk = document.getElementById("id_is_food_item");
    var foodBody = document.getElementById("tc-food-fields-wrap");
    var varSection = document.getElementById("tc-variable-builder-section");

    function filterSubcategories() {
      if (!catSel || !subSel) return;
      var cid = catSel.value;
      var curSub = subSel.value;
      var keepValid = false;
      Array.prototype.forEach.call(subSel.querySelectorAll("option[data-category]"), function (opt) {
        var show = !cid || opt.getAttribute("data-category") === cid;
        opt.hidden = !show;
        opt.disabled = !show;
        if (show && opt.value === curSub) keepValid = true;
      });
      if (!keepValid) subSel.value = "";
    }

    function syncFoodSection() {
      if (!foodBody) return;
      var selOpt = catSel && catSel.options[catSel.selectedIndex];
      var catIsFood = selOpt && selOpt.getAttribute("data-food") === "true";
      if (catIsFood && foodChk && !foodChk.checked) {
        foodChk.checked = true;
      }
      var show = (foodChk && foodChk.checked) || catIsFood;
      foodBody.style.display = show ? "block" : "none";
    }

    function syncVariableVisibility() {
      if (!varSection || !prodTypeSel) return;
      var isVar = prodTypeSel.value === "variable";
      varSection.style.display = isVar ? "block" : "none";
      var vds = document.getElementById("tc-variant-display-wrap");
      if (vds) vds.style.display = isVar ? "block" : "none";
    }

    function computeSellFromDiscount() {
      if (!mrpIn || !priceIn) return;
      var mrp = parseFloat(mrpIn.value);
      if (isNaN(mrp) || mrp <= 0) return;
      if (discChk && discChk.checked && discValIn) {
        var dval = parseFloat(discValIn.value || "0");
        var dtype = discTypeSel ? discTypeSel.value : "percentage";
        if (!isNaN(dval) && dval > 0) {
          var calc = dtype === "percentage" ? mrp * (100 - Math.min(99, dval)) / 100 : mrp - dval;
          priceIn.value = Math.max(1, calc).toFixed(2);
          updateLivePreview();
          return;
        }
      }
      if (!priceIn.value) {
        priceIn.value = mrp.toFixed(2);
      }
      updateLivePreview();
    }

    function computeDiscountFromSell() {
      if (!mrpIn || !priceIn || !discValIn) return;
      var mrp = parseFloat(mrpIn.value);
      var sell = parseFloat(priceIn.value);
      if (!isNaN(sell) && sell > 0 && (isNaN(mrp) || mrp <= 0)) {
        mrpIn.value = sell.toFixed(2);
        mrp = sell;
      }
      if (!isNaN(mrp) && !isNaN(sell) && mrp > sell) {
        if (discChk) discChk.checked = true;
        if (discTypeSel) discTypeSel.value = "percentage";
        discValIn.value = (((mrp - sell) / mrp) * 100).toFixed(2);
      }
      updateLivePreview();
    }

    function updateLivePreview() {
      var pName = document.getElementById("tc-card-preview-name");
      var pBrand = document.getElementById("tc-card-preview-brand");
      var pPrice = document.getElementById("tc-card-preview-price");
      var pMrp = document.getElementById("tc-card-preview-mrp");
      var pDisc = document.getElementById("tc-card-preview-disc");
      var pUnit = document.getElementById("tc-card-preview-unit");
      var pStock = document.getElementById("tc-card-preview-stock");
      if (!pName) return;

      var nameEl = document.getElementById("id_name");
      var brandEl = document.getElementById("id_brand");
      var packEl = document.getElementById("id_pack_size");
      var unitValEl = document.getElementById("id_unit_value");
      var unitEl = document.getElementById("id_unit");

      pName.textContent = (nameEl && nameEl.value.trim()) || "Product Name";
      if (pBrand) pBrand.textContent = (brandEl && brandEl.value.trim()) || "TipsyCart";

      var sell = priceIn ? parseFloat(priceIn.value) : 0;
      var mrp = mrpIn ? parseFloat(mrpIn.value) : 0;
      if (pPrice) pPrice.textContent = !isNaN(sell) && sell > 0 ? "₹" + sell.toFixed(2) : "₹0.00";
      if (pMrp && pDisc) {
        if (!isNaN(mrp) && !isNaN(sell) && mrp > sell && sell > 0) {
          pMrp.style.display = "inline";
          pMrp.textContent = "₹" + mrp.toFixed(2);
          pDisc.style.display = "inline-block";
          pDisc.textContent = Math.round(((mrp - sell) / mrp) * 100) + "% OFF";
        } else {
          pMrp.style.display = "none";
          pDisc.style.display = "none";
        }
      }
      if (pUnit) {
        var packTxt = (packEl && packEl.value.trim()) || "";
        if (!packTxt && unitValEl && unitValEl.value) {
          packTxt = unitValEl.value + (unitEl && unitEl.value ? " " + unitEl.value : "");
        }
        pUnit.textContent = packTxt;
        pUnit.style.display = packTxt ? "block" : "none";
      }
      if (pStock && stockIn) {
        var st = parseInt(stockIn.value || "0", 10);
        pStock.textContent = st > 0 ? "In Stock (" + st + ")" : "Out of Stock";
        pStock.style.color = st > 0 ? "#15803d" : "#b91c1c";
      }
    }

    if (catSel) {
      catSel.addEventListener("change", function () {
        filterSubcategories();
        syncFoodSection();
      });
      filterSubcategories();
    }
    if (foodChk) foodChk.addEventListener("change", syncFoodSection);
    syncFoodSection();

    if (prodTypeSel) prodTypeSel.addEventListener("change", syncVariableVisibility);
    syncVariableVisibility();

    if (mrpIn) mrpIn.addEventListener("input", computeSellFromDiscount);
    if (discChk) discChk.addEventListener("change", computeSellFromDiscount);
    if (discTypeSel) discTypeSel.addEventListener("change", computeSellFromDiscount);
    if (discValIn) discValIn.addEventListener("input", computeSellFromDiscount);
    if (priceIn) priceIn.addEventListener("input", computeDiscountFromSell);
    if (stockIn && availChk) {
      stockIn.addEventListener("input", function () {
        var v = parseInt(stockIn.value || "0", 10);
        if (v > 0 && !availChk.checked) availChk.checked = true;
        if (v <= 0) availChk.checked = false;
        updateLivePreview();
      });
    }

    ["id_name", "id_brand", "id_pack_size", "id_unit_value", "id_unit"].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.addEventListener("input", updateLivePreview);
    });
    updateLivePreview();

    // Primary image & Section 5 + Card preview live sync
    var imgFileIn = document.getElementById("id_image");
    var imgUrlIn = document.getElementById("id_image_url");
    var previewImg = document.getElementById("tc-card-preview-img");
    var sec5Img = document.getElementById("tc-section5-img-preview");
    function setPrimaryPreview(src) {
      if (previewImg) previewImg.src = src;
      if (sec5Img) sec5Img.src = src;
    }
    if (imgFileIn) {
      imgFileIn.addEventListener("change", function () {
        if (imgFileIn.files && imgFileIn.files[0]) {
          var reader = new FileReader();
          reader.onload = function (ev) { setPrimaryPreview(ev.target.result); };
          reader.readAsDataURL(imgFileIn.files[0]);
        }
      });
    }
    if (imgUrlIn) {
      imgUrlIn.addEventListener("input", function () {
        if (imgUrlIn.value.trim()) setPrimaryPreview(imgUrlIn.value.trim());
      });
    }

    var bulkGalleryIn = document.getElementById("id_bulk_gallery_images");
    var bulkGalleryStrip = document.getElementById("tc-bulk-gallery-pending-strip");
    if (bulkGalleryIn && bulkGalleryStrip) {
      bulkGalleryIn.addEventListener("change", function () {
        bulkGalleryStrip.innerHTML = "";
        Array.prototype.slice.call(bulkGalleryIn.files || []).forEach(function (file) {
          var r = new FileReader();
          r.onload = function (ev) {
            var card = document.createElement("div");
            card.className = "tc-img-chip";
            card.innerHTML = '<img src="' + ev.target.result + '"><div style="font-size:10px;color:#0284c7;">Pending</div>';
            bulkGalleryStrip.appendChild(card);
          };
          r.readAsDataURL(file);
        });
      });
    }

    // Similar products filter
    var simSearch = document.getElementById("tc-similar-filter");
    var simBox = document.getElementById("tc-similar-list");
    if (simSearch && simBox) {
      simSearch.addEventListener("input", function () {
        var q = simSearch.value.trim().toLowerCase();
        Array.prototype.forEach.call(simBox.querySelectorAll(".tc-sim-item"), function (row) {
          row.style.display = !q || row.textContent.toLowerCase().indexOf(q) !== -1 ? "flex" : "none";
        });
      });
    }

    /* Inline Quick Category / Subcategory Proposal Modal */
    var taxModal = document.getElementById("tc-inline-tax-modal");
    if (taxModal && catSel && subSel) {
      var taxMode = "category";
      var taxTitle = document.getElementById("tc-tax-modal-title");
      var taxParentWrap = document.getElementById("tc-tax-parent-wrap");
      var taxParentSel = document.getElementById("tc-tax-parent-cat");
      var taxFoodWrap = document.getElementById("tc-tax-food-wrap");
      var taxErr = document.getElementById("tc-tax-modal-err");
      var taxNameIn = document.getElementById("tc-tax-modal-name");
      var taxDescIn = document.getElementById("tc-tax-modal-desc");
      var taxImgIn = document.getElementById("tc-tax-modal-img");
      var taxFoodIn = document.getElementById("tc-tax-modal-food");

      function closeTaxModal() {
        taxModal.classList.remove("open");
        if (taxErr) taxErr.style.display = "none";
      }

      Array.prototype.forEach.call(document.querySelectorAll("[data-open-tax-modal]"), function (btn) {
        btn.addEventListener("click", function () {
          taxMode = btn.getAttribute("data-open-tax-modal") || "category";
          taxErr.style.display = "none";
          taxNameIn.value = "";
          taxDescIn.value = "";
          if (taxImgIn) taxImgIn.value = "";
          if (taxMode === "subcategory") {
            taxTitle.textContent = "Propose New Subcategory";
            taxParentWrap.style.display = "block";
            taxFoodWrap.style.display = "none";
            taxParentSel.innerHTML = catSel.innerHTML;
            if (catSel.value) taxParentSel.value = catSel.value;
          } else {
            taxTitle.textContent = "Propose New Category";
            taxParentWrap.style.display = "none";
            taxFoodWrap.style.display = "block";
            if (taxFoodIn) taxFoodIn.checked = false;
          }
          taxModal.classList.add("open");
        });
      });

      document.getElementById("tc-tax-modal-close").addEventListener("click", closeTaxModal);
      document.getElementById("tc-tax-modal-cancel").addEventListener("click", closeTaxModal);
      taxModal.addEventListener("click", function (ev) { if (ev.target === taxModal) closeTaxModal(); });

      document.getElementById("tc-tax-modal-submit").addEventListener("click", function () {
        var endpoint = taxMode === "subcategory" ? taxModal.getAttribute("data-sub-api") : taxModal.getAttribute("data-cat-api");
        var fd = new FormData();
        var csrfEl = form.querySelector("input[name='csrfmiddlewaretoken']");
        if (csrfEl) fd.append("csrfmiddlewaretoken", csrfEl.value);
        fd.append("name", taxNameIn.value.trim());
        fd.append("description", taxDescIn.value.trim());
        if (taxMode === "subcategory") {
          fd.append("category", taxParentSel.value);
        } else if (taxFoodIn && taxFoodIn.checked) {
          fd.append("is_food_category", "1");
        }
        if (taxImgIn && taxImgIn.files && taxImgIn.files[0]) {
          fd.append("image", taxImgIn.files[0]);
        }

        fetch(endpoint, { method: "POST", body: fd, credentials: "same-origin" })
          .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
          .then(function (res) {
            if (!res.ok) {
              taxErr.textContent = res.data.error || "Could not submit.";
              taxErr.style.display = "block";
              return;
            }
            if (taxMode === "category" && res.data.category) {
              var c = res.data.category;
              var opt = document.createElement("option");
              opt.value = String(c.id);
              opt.setAttribute("data-food", c.is_food_category ? "true" : "false");
              opt.textContent = c.name + " [Pending Approval]";
              catSel.appendChild(opt);
              catSel.value = String(c.id);
              filterSubcategories();
              syncFoodSection();
            } else if (taxMode === "subcategory" && res.data.subcategory) {
              var s = res.data.subcategory;
              var sOpt = document.createElement("option");
              sOpt.value = String(s.id);
              sOpt.setAttribute("data-category", String(s.category_id));
              sOpt.textContent = s.name + " [Pending]";
              subSel.appendChild(sOpt);
              catSel.value = String(s.category_id);
              filterSubcategories();
              subSel.value = String(s.id);
            }
            closeTaxModal();
          })
          .catch(function () {
            taxErr.textContent = "Network error while submitting.";
            taxErr.style.display = "block";
          });
      });
    }

    /* 3. Variable Product Builder (Admin Swatches, Two-Way Variant Discount, Primary & Multi-Images) */
    var initEl = document.getElementById("tc-portal-var-data");
    if (!initEl) return;

    var masterColors = [];
    var colours = [];
    var sizes = [];
    var variants = [];
    var FALLBACK_COLORS = [
      { id: "", name: "Black", hex_code: "#000000" },
      { id: "", name: "White", hex_code: "#FFFFFF" },
      { id: "", name: "Red", hex_code: "#D0112B" },
      { id: "", name: "Pink", hex_code: "#FFC0CB" },
      { id: "", name: "Rose Pink", hex_code: "#DE5B7B" },
      { id: "", name: "Blue", hex_code: "#0000FF" },
      { id: "", name: "Sky Blue", hex_code: "#87CEEB" },
      { id: "", name: "Navy Blue", hex_code: "#000080" },
      { id: "", name: "Green", hex_code: "#008000" },
      { id: "", name: "Yellow", hex_code: "#FFFF00" },
      { id: "", name: "Orange", hex_code: "#FFA500" },
      { id: "", name: "Purple", hex_code: "#800080" },
      { id: "", name: "Maroon", hex_code: "#800000" },
      { id: "", name: "Brown", hex_code: "#A52A2A" },
      { id: "", name: "Beige", hex_code: "#F5F5DC" },
      { id: "", name: "Cream", hex_code: "#FFFDD0" },
      { id: "", name: "Grey", hex_code: "#808080" },
      { id: "", name: "Gold", hex_code: "#D4AF37" },
      { id: "", name: "Silver", hex_code: "#C0C0C0" },
      { id: "", name: "Peach", hex_code: "#FFDAB9" }
    ];
    try {
      masterColors = JSON.parse(initEl.getAttribute("data-master-colors") || "[]");
      colours = JSON.parse(initEl.getAttribute("data-colours") || "[]");
      sizes = JSON.parse(initEl.getAttribute("data-sizes") || "[]");
      variants = JSON.parse(initEl.getAttribute("data-variants") || "[]");
    } catch (e) { /* keep defaults */ }
    if (!masterColors || !masterColors.length) {
      masterColors = FALLBACK_COLORS;
    }

    var seq = 1;
    function uid(prefix) { return prefix + "_" + Date.now() + "_" + (seq++); }

    var coloursWrap = document.getElementById("tc-var-colours-list");
    var sizesWrap = document.getElementById("tc-var-sizes-list");
    var variantsWrap = document.getElementById("tc-var-variants-list");
    var fileBin = document.getElementById("tc-var-file-bin");

    var fileInputsRegistry = {};
    function getOrCreateFileInput(inputName, multiple) {
      if (fileInputsRegistry[inputName]) return fileInputsRegistry[inputName];
      var inp = document.createElement("input");
      inp.type = "file";
      inp.name = inputName;
      inp.accept = "image/*";
      if (multiple) inp.multiple = true;
      inp.className = "tc-hidden-file";
      fileBin.appendChild(inp);
      fileInputsRegistry[inputName] = inp;
      return inp;
    }

    function previewFilesInto(filesList, container) {
      container.innerHTML = "";
      Array.prototype.slice.call(filesList || []).forEach(function (f) {
        var r = new FileReader();
        r.onload = function (ev) {
          var div = document.createElement("div");
          div.className = "tc-img-chip";
          div.innerHTML = '<img src="' + ev.target.result + '"><div style="font-size:10px;color:#0284c7;">Queued</div>';
          container.appendChild(div);
        };
        r.readAsDataURL(f);
      });
    }

    function findColourByKey(key) {
      return colours.find(function (c) { return !c._deleted && c.client_key === key; });
    }

    function renderColours() {
      if (!coloursWrap) return;
      coloursWrap.innerHTML = "";
      colours.forEach(function (c, idx) {
        if (c._deleted) return;
        if (!c.client_key) c.client_key = uid("c");
        c.delete_image_ids = c.delete_image_ids || [];
        var hexVal = (c.color_code || "#000000").slice(0, 7);

        var row = document.createElement("div");
        row.className = "tc-var-row-card";

        var masterOpts = '<option value="">-- Select Colour from Library --</option>' + masterColors.map(function (mc, mcIdx) {
          var optVal = mc.id ? String(mc.id) : ("preset_" + mcIdx);
          var isSel = mc.id
            ? (String(c.color_master_id || "") === String(mc.id))
            : ((c.name || "").toLowerCase() === (mc.name || "").toLowerCase() && (c.color_code || "").toUpperCase() === (mc.hex_code || "").toUpperCase());
          return '<option value="' + esc(optVal) + '"' + (isSel ? ' selected' : '') + '>' + esc(mc.name) + ' (' + esc(mc.hex_code) + ')</option>';
        }).join("");

        var quickSwatchesHtml = masterColors.slice(0, 18).map(function (mc, mcIdx) {
          var optVal = mc.id ? String(mc.id) : ("preset_" + mcIdx);
          return '<button type="button" class="tc-c-quick-swatch" data-opt="' + esc(optVal) + '" title="' + esc(mc.name) + ' (' + esc(mc.hex_code) + ')" style="display:inline-flex;align-items:center;gap:5px;padding:3px 8px;border:1px solid #e2e8f0;border-radius:999px;background:#fff;font-size:11px;font-weight:600;color:#334155;cursor:pointer;">' +
            '<span style="width:11px;height:11px;border-radius:50%;background:' + esc(mc.hex_code) + ';border:1px solid rgba(15,23,42,.2);display:inline-block;"></span>' +
            esc(mc.name) + '</button>';
        }).join("");

        row.innerHTML =
          '<div style="display:flex;align-items:center;gap:10px;margin-bottom:8px;flex-wrap:wrap;">' +
          '  <span class="tc-colour-swatch-dot" style="background-color:' + esc(hexVal) + ';"></span>' +
          '  <strong class="tc-c-swatch-label" style="font-size:13.5px;color:#0f172a;">' + esc(c.name || "New Colour") + '</strong>' +
          '  <span class="tc-c-hex-badge" style="font-family:monospace;font-size:11.5px;color:#475569;background:#f1f5f9;padding:2px 7px;border-radius:6px;">' + esc(hexVal.toUpperCase()) + '</span>' +
          '  <label style="margin-left:auto;font-size:12px;display:inline-flex;align-items:center;gap:4px;cursor:pointer;"><input type="checkbox" class="tc-c-active" ' + (c.is_active !== false ? 'checked' : '') + ' style="width:auto;"> Active</label>' +
          '  <button type="button" class="tc-danger-mini tc-c-remove">Remove</button>' +
          '</div>' +
          '<div style="display:flex;gap:5px;flex-wrap:wrap;margin-bottom:10px;padding:7px 9px;background:#f8fafc;border:1px dashed #cbd5e1;border-radius:8px;">' +
          '  <span style="font-size:11px;font-weight:700;color:#64748b;align-self:center;margin-right:4px;">Quick Pick:</span>' + quickSwatchesHtml +
          '</div>' +
          '<div class="tc-form-grid-3">' +
          '  <div><label>Colour Name *</label><input type="text" class="tc-c-name" value="' + esc(c.name || "") + '" placeholder="e.g. Crimson Red"></div>' +
          '  <div><label>Colour Master Library</label><select class="tc-c-master">' + masterOpts + '</select></div>' +
          '  <div style="display:flex;gap:8px;align-items:flex-end;flex-wrap:wrap;min-width:0;">' +
          '    <div style="flex:1 1 95px;min-width:85px;"><label>HEX Code</label><input type="text" class="tc-c-hex" value="' + esc(c.color_code || "#000000") + '"></div>' +
          '    <input type="color" class="tc-c-picker" value="' + esc(hexVal) + '" style="width:42px;height:38px;padding:2px;cursor:pointer;flex:0 0 auto;">' +
          '    <div style="width:74px;min-width:68px;flex:0 0 auto;"><label>Order</label><input type="number" min="0" class="tc-c-order" value="' + esc(c.display_order != null ? c.display_order : idx) + '" style="width:100%;box-sizing:border-box;"></div>' +
          '  </div>' +
          '</div>' +
          '<div style="margin-top:10px;display:flex;gap:10px;align-items:center;flex-wrap:wrap;">' +
          '  <button type="button" class="tc-upload-pill-btn tc-c-pick-files">📸 Add Multiple Colour Photos</button>' +
          '  <span class="tc-c-file-count" style="font-size:12px;color:#475569;"></span>' +
          '</div>' +
          '<div class="tc-img-strip tc-c-existing-imgs"></div>' +
          '<div class="tc-img-strip tc-c-pending-imgs"></div>';

        var dot = row.querySelector(".tc-colour-swatch-dot");
        var lbl = row.querySelector(".tc-c-swatch-label");
        var hexBadge = row.querySelector(".tc-c-hex-badge");
        var nameInp = row.querySelector(".tc-c-name");
        var masterSel = row.querySelector(".tc-c-master");
        var hexInp = row.querySelector(".tc-c-hex");
        var pickInp = row.querySelector(".tc-c-picker");
        var ordInp = row.querySelector(".tc-c-order");
        var activeChk = row.querySelector(".tc-c-active");

        function updateSwatchUI(codeVal) {
          dot.style.backgroundColor = codeVal;
          hexBadge.textContent = codeVal.toUpperCase();
        }

        nameInp.addEventListener("input", function () {
          c.name = nameInp.value;
          lbl.textContent = c.name || "New Colour";
          renderVariants();
        });
        function applyMasterOption(optVal) {
          var found = null;
          if (optVal && optVal.indexOf("preset_") === 0) {
            found = masterColors[parseInt(optVal.replace("preset_", ""), 10)] || null;
            c.color_master_id = "";
          } else {
            found = masterColors.find(function (m) { return String(m.id) === String(optVal); });
            c.color_master_id = optVal;
          }
          if (found) {
            c.name = found.name;
            nameInp.value = found.name;
            lbl.textContent = found.name;
            c.color_code = found.hex_code;
            hexInp.value = found.hex_code;
            pickInp.value = found.hex_code;
            updateSwatchUI(found.hex_code);
            renderVariants();
          }
        }
        masterSel.addEventListener("change", function () {
          applyMasterOption(masterSel.value);
        });
        Array.prototype.slice.call(row.querySelectorAll(".tc-c-quick-swatch")).forEach(function (swBtn) {
          swBtn.addEventListener("click", function () {
            var ov = swBtn.getAttribute("data-opt");
            masterSel.value = ov;
            applyMasterOption(ov);
          });
        });
        hexInp.addEventListener("input", function () {
          c.color_code = hexInp.value;
          updateSwatchUI(c.color_code);
          if (/^#[0-9a-f]{6}$/i.test(c.color_code)) pickInp.value = c.color_code;
        });
        pickInp.addEventListener("input", function () {
          c.color_code = pickInp.value.toUpperCase();
          hexInp.value = c.color_code;
          updateSwatchUI(c.color_code);
          renderVariants();
        });
        ordInp.addEventListener("input", function () { c.display_order = parseInt(ordInp.value || "0", 10); });
        activeChk.addEventListener("change", function () { c.is_active = activeChk.checked; });
        row.querySelector(".tc-c-remove").addEventListener("click", function () {
          c._deleted = true;
          renderColours();
          renderVariants();
        });

        var fileInp = getOrCreateFileInput("colour_files_" + c.client_key, true);
        var pendingStrip = row.querySelector(".tc-c-pending-imgs");
        var countLbl = row.querySelector(".tc-c-file-count");
        if (fileInp.files && fileInp.files.length) {
          countLbl.textContent = fileInp.files.length + " new photo(s) queued";
          previewFilesInto(fileInp.files, pendingStrip);
        }
        fileInp.onchange = function () {
          countLbl.textContent = (fileInp.files ? fileInp.files.length : 0) + " new photo(s) queued";
          previewFilesInto(fileInp.files, pendingStrip);
        };
        row.querySelector(".tc-c-pick-files").addEventListener("click", function () { fileInp.click(); });

        var exStrip = row.querySelector(".tc-c-existing-imgs");
        (c.images || []).forEach(function (im) {
          if (c.delete_image_ids.indexOf(im.id) !== -1) return;
          var card = document.createElement("div");
          card.className = "tc-img-chip" + (im.is_primary ? " is-primary" : "");
          card.innerHTML =
            '<img src="' + esc(im.url) + '">' +
            '<div class="tc-img-chip-ctrls">' +
            '  <label title="Primary"><input type="radio" name="c_prim_' + c.client_key + '" ' + (im.is_primary ? "checked" : "") + '> ★</label>' +
            '  <button type="button" style="border:none;background:none;color:#dc2626;cursor:pointer;font-weight:700;" title="Remove">✕</button>' +
            '</div>';
          card.querySelector("input").addEventListener("change", function () {
            c.primary_image_id = im.id;
            (c.images || []).forEach(function (x) { x.is_primary = x.id === im.id; });
            renderColours();
          });
          card.querySelector("button").addEventListener("click", function () {
            c.delete_image_ids.push(im.id);
            renderColours();
          });
          exStrip.appendChild(card);
        });

        coloursWrap.appendChild(row);
      });
    }

    function renderSizes() {
      if (!sizesWrap) return;
      sizesWrap.innerHTML = "";
      sizes.forEach(function (s, idx) {
        if (s._deleted) return;
        if (!s.client_key) s.client_key = uid("s");
        var row = document.createElement("div");
        row.className = "tc-var-row-card";
        row.innerHTML =
          '<div class="tc-form-grid-3" style="align-items:end;">' +
          '  <div style="min-width:0;"><label>Size / Pack / Weight Option *</label><input type="text" class="tc-s-name" value="' + esc(s.name || "") + '" placeholder="e.g. 250g, 500g, 1kg, S, M, L"></div>' +
          '  <div style="min-width:0;"><label>Order</label><input type="number" min="0" class="tc-s-order" value="' + esc(s.display_order != null ? s.display_order : idx) + '"></div>' +
          '  <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;padding-bottom:4px;">' +
          '    <label style="font-size:12px;display:inline-flex;align-items:center;gap:5px;cursor:pointer;margin:0;"><input type="checkbox" class="tc-s-active" ' + (s.is_active !== false ? 'checked' : '') + ' style="width:auto;"> Active</label>' +
          '    <button type="button" class="tc-danger-mini tc-s-remove">Remove</button>' +
          '  </div>' +
          '</div>';

        var sName = row.querySelector(".tc-s-name");
        var sOrd = row.querySelector(".tc-s-order");
        var sAct = row.querySelector(".tc-s-active");
        sName.addEventListener("input", function () { s.name = sName.value; renderVariants(); });
        sOrd.addEventListener("input", function () { s.display_order = parseInt(sOrd.value || "0", 10); });
        sAct.addEventListener("change", function () { s.is_active = sAct.checked; });
        row.querySelector(".tc-s-remove").addEventListener("click", function () {
          s._deleted = true;
          renderSizes();
          renderVariants();
        });
        sizesWrap.appendChild(row);
      });
    }

    function renderVariants() {
      if (!variantsWrap) return;
      variantsWrap.innerHTML = "";
      var activeCols = colours.filter(function (c) { return !c._deleted && (c.name || "").trim(); });
      var activeSizes = sizes.filter(function (s) { return !s._deleted && (s.name || "").trim(); });

      variants.forEach(function (v) {
        if (v._deleted) return;
        if (!v.client_key) v.client_key = uid("v");
        v.delete_image_ids = v.delete_image_ids || [];

        var colObj = findColourByKey(v.colour_key);
        var swatchHtml = colObj
          ? '<span class="tc-colour-swatch-dot" style="width:18px;height:18px;background-color:' + esc((colObj.color_code || "#000").slice(0, 7)) + ';"></span><strong>' + esc(colObj.name) + '</strong>'
          : '<span style="color:#64748b;font-size:12px;">Standard Option</span>';

        var mrpNum = parseFloat(v.original_price || "");
        var priceNum = parseFloat(v.price || "");
        var discText = (!isNaN(mrpNum) && !isNaN(priceNum) && mrpNum > priceNum && priceNum > 0)
          ? Math.round(((mrpNum - priceNum) / mrpNum) * 100) + "% OFF"
          : "";

        var colOpts = '<option value="">-- Any Colour --</option>' + activeCols.map(function (c) {
          return '<option value="' + esc(c.client_key) + '"' + (v.colour_key === c.client_key ? " selected" : "") + '>' + esc(c.name) + '</option>';
        }).join("");
        var sizeOpts = '<option value="">-- Any Size --</option>' + activeSizes.map(function (s) {
          return '<option value="' + esc(s.client_key) + '"' + (v.size_key === s.client_key ? " selected" : "") + '>' + esc(s.name) + '</option>';
        }).join("");

        var card = document.createElement("div");
        card.className = "tc-var-row-card";
        card.innerHTML =
          '<div style="display:flex;align-items:center;gap:8px;margin-bottom:10px;flex-wrap:wrap;">' +
          '  ' + swatchHtml +
          '  <span class="tc-var-disc-pill" style="' + (discText ? '' : 'display:none;') + '">' + esc(discText) + '</span>' +
          '  <label style="margin-left:auto;font-size:12px;display:inline-flex;align-items:center;gap:4px;cursor:pointer;"><input type="checkbox" class="tc-v-active" ' + (v.is_active !== false ? 'checked' : '') + ' style="width:auto;"> Active</label>' +
          '  <button type="button" class="tc-danger-mini tc-v-remove">Remove</button>' +
          '</div>' +
          '<div class="tc-form-grid-3">' +
          '  <div><label>Colour</label><select class="tc-v-col">' + colOpts + '</select></div>' +
          '  <div><label>Size / Pack</label><select class="tc-v-size">' + sizeOpts + '</select></div>' +
          '  <div><label>Variant Title</label><input type="text" class="tc-v-title" value="' + esc(v.variant_name || "") + '" placeholder="e.g. Ruby Red / 500g"></div>' +
          '  <div><label>MRP (₹)</label><input type="number" step="0.01" min="0" class="tc-v-mrp" value="' + esc(v.original_price || "") + '"></div>' +
          '  <div><label>Discount (%)</label><input type="number" step="0.01" min="0" max="99" class="tc-v-disc" value="' + esc(v.discount_value || "0") + '" placeholder="Auto %"></div>' +
          '  <div><label>Selling Price (₹) *</label><input type="number" step="0.01" min="0" class="tc-v-price" value="' + esc(v.price || "") + '"></div>' +
          '  <div><label>Stock *</label><input type="number" min="0" class="tc-v-stock" value="' + esc(v.stock != null ? v.stock : 0) + '"></div>' +
          '  <div><label>Variant SKU</label><input type="text" class="tc-v-sku" value="' + esc(v.sku || "") + '" placeholder="Optional SKU"></div>' +
          '  <div style="display:flex;gap:6px;align-items:flex-end;flex-wrap:wrap;">' +
          '    <button type="button" class="tc-upload-pill-btn tc-v-pick-primary">🖼️ Primary Photo</button>' +
          '    <button type="button" class="tc-upload-pill-btn tc-v-pick-files">📸 Multi Photos</button>' +
          '  </div>' +
          '</div>' +
          '<span class="tc-v-file-count" style="display:block;margin-top:6px;font-size:11.5px;color:#475569;"></span>' +
          '<div class="tc-img-strip tc-v-existing-imgs"></div>' +
          '<div class="tc-img-strip tc-v-pending-imgs"></div>';

        var colSel = card.querySelector(".tc-v-col");
        var szSel = card.querySelector(".tc-v-size");
        var titleIn = card.querySelector(".tc-v-title");
        var vMrp = card.querySelector(".tc-v-mrp");
        var vDisc = card.querySelector(".tc-v-disc");
        var vPrice = card.querySelector(".tc-v-price");
        var vStock = card.querySelector(".tc-v-stock");
        var vSku = card.querySelector(".tc-v-sku");
        var vAct = card.querySelector(".tc-v-active");
        var vPill = card.querySelector(".tc-var-disc-pill");

        function updateVarDiscPill() {
          var m = parseFloat(vMrp.value || "");
          var p = parseFloat(vPrice.value || "");
          if (!isNaN(m) && !isNaN(p) && m > p && p > 0) {
            vPill.style.display = "inline-block";
            vPill.textContent = Math.round(((m - p) / m) * 100) + "% OFF";
          } else {
            vPill.style.display = "none";
          }
        }

        function calcVarSell() {
          var m = parseFloat(vMrp.value || "");
          var d = parseFloat(vDisc.value || "0");
          if (!isNaN(m) && m > 0) {
            if (!isNaN(d) && d > 0) {
              var s = Math.max(1, m * (100 - Math.min(99, d)) / 100).toFixed(2);
              vPrice.value = s;
              v.price = s;
              v.discount_enabled = true;
              v.discount_type = "percentage";
              v.discount_value = String(d);
            } else {
              v.discount_enabled = false;
              v.discount_value = "0.00";
            }
            v.original_price = vMrp.value;
            updateVarDiscPill();
          }
        }

        colSel.addEventListener("change", function () { v.colour_key = colSel.value; renderVariants(); });
        szSel.addEventListener("change", function () { v.size_key = szSel.value; });
        titleIn.addEventListener("input", function () { v.variant_name = titleIn.value; });
        vMrp.addEventListener("input", calcVarSell);
        vDisc.addEventListener("input", calcVarSell);
        vPrice.addEventListener("input", function () {
          v.price = vPrice.value;
          var m = parseFloat(vMrp.value || "");
          var p = parseFloat(vPrice.value || "");
          if (!isNaN(p) && p > 0 && (isNaN(m) || m <= 0)) {
            vMrp.value = p.toFixed(2);
            v.original_price = vMrp.value;
            m = p;
          }
          if (!isNaN(m) && !isNaN(p) && m > p) {
            var pct = (((m - p) / m) * 100).toFixed(2);
            vDisc.value = pct;
            v.discount_enabled = true;
            v.discount_type = "percentage";
            v.discount_value = pct;
          } else {
            vDisc.value = "0";
            v.discount_enabled = false;
            v.discount_value = "0.00";
          }
          updateVarDiscPill();
        });
        vStock.addEventListener("input", function () { v.stock = parseInt(vStock.value || "0", 10); });
        vSku.addEventListener("input", function () { v.sku = vSku.value; });
        vAct.addEventListener("change", function () { v.is_active = vAct.checked; });
        card.querySelector(".tc-v-remove").addEventListener("click", function () {
          v._deleted = true;
          renderVariants();
        });

        var vpInp = getOrCreateFileInput("variant_primary_file_" + v.client_key, false);
        var vfInp = getOrCreateFileInput("variant_files_" + v.client_key, true);
        var vpStrip = card.querySelector(".tc-v-pending-imgs");
        var vCount = card.querySelector(".tc-v-file-count");

        function refreshVarPending() {
          var combined = [];
          if (vpInp.files && vpInp.files[0]) combined.push(vpInp.files[0]);
          if (vfInp.files && vfInp.files.length) {
            Array.prototype.forEach.call(vfInp.files, function (f) { combined.push(f); });
          }
          vCount.textContent = combined.length ? combined.length + " variant photo(s) queued" : "";
          previewFilesInto(combined, vpStrip);
        }
        refreshVarPending();
        vpInp.onchange = refreshVarPending;
        vfInp.onchange = refreshVarPending;
        card.querySelector(".tc-v-pick-primary").addEventListener("click", function () { vpInp.click(); });
        card.querySelector(".tc-v-pick-files").addEventListener("click", function () { vfInp.click(); });

        var veStrip = card.querySelector(".tc-v-existing-imgs");
        (v.images || []).forEach(function (im) {
          if (v.delete_image_ids.indexOf(im.id) !== -1) return;
          var chip = document.createElement("div");
          chip.className = "tc-img-chip" + (im.is_primary ? " is-primary" : "");
          chip.innerHTML =
            '<img src="' + esc(im.url) + '">' +
            '<div class="tc-img-chip-ctrls">' +
            '  <label title="Primary"><input type="radio" name="v_prim_' + v.client_key + '" ' + (im.is_primary ? "checked" : "") + '> ★</label>' +
            '  <button type="button" style="border:none;background:none;color:#dc2626;cursor:pointer;font-weight:700;" title="Remove">✕</button>' +
            '</div>';
          chip.querySelector("input").addEventListener("change", function () {
            v.primary_image_id = im.id;
            (v.images || []).forEach(function (x) { x.is_primary = x.id === im.id; });
            renderVariants();
          });
          chip.querySelector("button").addEventListener("click", function () {
            v.delete_image_ids.push(im.id);
            renderVariants();
          });
          veStrip.appendChild(chip);
        });

        variantsWrap.appendChild(card);
      });
    }

    var addColBtn = document.getElementById("tc-btn-add-colour");
    if (addColBtn) {
      addColBtn.addEventListener("click", function () {
        colours.push({ client_key: uid("c"), name: "", color_code: "#A51655", display_order: colours.length, is_active: true, images: [] });
        renderColours();
      });
    }

    var addSizeBtn = document.getElementById("tc-btn-add-size");
    if (addSizeBtn) {
      addSizeBtn.addEventListener("click", function () {
        sizes.push({ client_key: uid("s"), name: "", display_order: sizes.length, is_active: true });
        renderSizes();
      });
    }

    var addVarBtn = document.getElementById("tc-btn-add-variant");
    if (addVarBtn) {
      addVarBtn.addEventListener("click", function () {
        variants.push({
          client_key: uid("v"),
          colour_key: "",
          size_key: "",
          variant_name: "",
          sku: "",
          original_price: mrpIn ? mrpIn.value : "",
          price: priceIn ? priceIn.value : "",
          discount_value: discValIn ? discValIn.value : "0",
          stock: stockIn ? parseInt(stockIn.value || "0", 10) : 10,
          is_active: true,
          images: [],
        });
        renderVariants();
      });
    }

    var genBtn = document.getElementById("tc-btn-generate-variants");
    if (genBtn) {
      genBtn.addEventListener("click", function () {
        var activeCols = colours.filter(function (c) { return !c._deleted && (c.name || "").trim(); });
        var activeSizes = sizes.filter(function (s) { return !s._deleted && (s.name || "").trim(); });
        if (!activeCols.length && !activeSizes.length) {
          alert("Please add at least one Colour or Size/Weight option first.");
          return;
        }
        var colPool = activeCols.length ? activeCols : [null];
        var sizePool = activeSizes.length ? activeSizes : [null];
        var existingPairs = {};
        variants.forEach(function (v) {
          if (!v._deleted) existingPairs[(v.colour_key || "") + "|" + (v.size_key || "")] = true;
        });

        colPool.forEach(function (c) {
          sizePool.forEach(function (s) {
            var ck = c ? c.client_key : "";
            var sk = s ? s.client_key : "";
            var key = ck + "|" + sk;
            if (existingPairs[key]) return;
            var labelParts = [];
            if (c) labelParts.push(c.name.trim());
            if (s) labelParts.push(s.name.trim());
            variants.push({
              client_key: uid("v"),
              colour_key: ck,
              size_key: sk,
              variant_name: labelParts.join(" / "),
              sku: "",
              original_price: mrpIn ? mrpIn.value : "",
              price: priceIn ? priceIn.value : "",
              discount_value: discValIn ? discValIn.value : "0",
              stock: stockIn ? parseInt(stockIn.value || "10", 10) : 10,
              is_active: true,
              images: [],
            });
            existingPairs[key] = true;
          });
        });
        renderVariants();
      });
    }

    form.addEventListener("submit", function () {
      var hCols = document.getElementById("id_tc_colours_json");
      var hSizes = document.getElementById("id_tc_sizes_json");
      var hVars = document.getElementById("id_tc_variants_json");
      if (hCols) hCols.value = JSON.stringify(colours);
      if (hSizes) hSizes.value = JSON.stringify(sizes);
      if (hVars) hVars.value = JSON.stringify(variants);
    });

    renderColours();
    renderSizes();
    renderVariants();
  }

  document.addEventListener("DOMContentLoaded", function () {
    initPortalSearchBar();
    initPortalProductForm();
  });
})();
