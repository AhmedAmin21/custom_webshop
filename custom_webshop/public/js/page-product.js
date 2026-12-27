/* ==========================================================================
   CNCLeaders — Product Detail Page Controller
   Uses webshop APIs (get_product_filter_data, get_product_info_for_website)
   + server PRODUCT_BOOTSTRAP for specs, slideshow, recommended, wishlist
   Depends on: store.js
   ========================================================================== */

let currentDetailQty = 1;
let currentItemCode = null;
let currentBootstrap = null;
let currentWished = false;
let wishlistEnabled = false;

function getBootstrap() {
    if (currentBootstrap) return currentBootstrap;
    const raw = window.PRODUCT_BOOTSTRAP;
    if (!raw || raw === "null") {
        currentBootstrap = {};
        return currentBootstrap;
    }
    try {
        currentBootstrap = typeof raw === "string" ? JSON.parse(raw) : raw;
    } catch {
        currentBootstrap = {};
    }
    return currentBootstrap;
}

function escapeHtml(str) {
    if (!str) return "";
    return String(str)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
}

function stripHtml(html) {
    if (!html) return "";
    const tmp = document.createElement("div");
    tmp.innerHTML = html;
    return (tmp.textContent || tmp.innerText || "").trim();
}

/* ── Fetch Website Item data ─────────────────────────────────────────────── */
function loadProductDetail(itemName) {
    const container = document.getElementById("product-detail-container");
    if (!container) return;

    if (!itemName) {
        container.innerHTML = `<div style="text-align:center;padding:80px;color:var(--text-muted);">
            <p>No product specified. <a href="/catalog" style="color:var(--primary-blue);">Browse catalog</a></p></div>`;
        return;
    }

    container.innerHTML = `<div style="text-align:center;padding:80px;color:var(--text-muted);">${Store.t("loading")}</div>`;

    const bootstrap = getBootstrap();

    Store.call("custom_webshop.api.catalog.get_full_product_page_data", { item_name: itemName })
        .then(data => {
            if (!data || data.error || !data.item) {
                container.innerHTML = `<div style="text-align:center;padding:80px;color:var(--text-muted);">
                    <p>Product not found. <a href="/catalog" style="color:var(--primary-blue);">Browse catalog</a></p></div>`;
                return;
            }
            const item = data.item;
            const info = data.product_info;
            const specs = (data.specifications && data.specifications.length)
                ? data.specifications
                : (bootstrap.specifications || []);
            currentItemCode = item.item_code || item.name;
            
            renderDetailView(item, info, bootstrap, specs);
        })
        .catch(err => {
            container.innerHTML = `<div style="text-align:center;padding:80px;color:var(--text-muted);">${Store.t("error_generic")}</div>`;
            console.error("Product detail load failed:", err);
        });
}

/* ── Render detail layout ────────────────────────────────────────────────── */
function renderDetailView(item, productInfoData, bootstrap, specifications) {
    const container = document.getElementById("product-detail-container");
    if (!container) return;

    bootstrap = bootstrap || getBootstrap();
    const settings = bootstrap.settings || {};
    const productInfo = (productInfoData && productInfoData.product_info) || {};
    const cartSettings = (productInfoData && productInfoData.cart_settings) || settings;

    wishlistEnabled = Boolean(settings.enable_wishlist);
    currentWished = Boolean(bootstrap.wished);

    const displayName = item.web_item_name || item.item_name || item.name || "";
    const rawDesc = (bootstrap.item_description || item.description || item.web_long_description || item.short_description || "").trim();
    const hasHtmlTags = /<[a-z][\s\S]*>/i.test(rawDesc);
    const descriptionHtml = hasHtmlTags ? rawDesc : (rawDesc ? `<p>${escapeHtml(rawDesc)}</p>` : "");
    const mainImg = bootstrap.item_image || item.image || item.website_image || "/assets/custom_webshop/images/placeholder.svg";

    const slides = (bootstrap.slides && bootstrap.slides.length)
        ? bootstrap.slides
        : [{ image: mainImg }];
    const galleryImages = slides.map(s => s.image).filter(Boolean);
    const uniqueImages = [...new Set(galleryImages.length ? galleryImages : [mainImg])];

    const priceStr = productInfo.price
        ? (productInfo.price.formatted_price || productInfo.price.formatted_price_sales_uom || Store.productPrice(item))
        : Store.productPrice(item);

    const showStock = cartSettings.show_stock_availability !== false;
    const inStock = productInfo.in_stock !== false && productInfo.in_stock !== 0;
    const onBackorder = Boolean(productInfo.on_backorder);

    document.title = `CNCLeaders | ${displayName}`;

    const stockHTML = !inStock
        ? `<div class="product-stock-notice product-stock-notice--detail">${escapeHtml(Store.t("stock_out"))}</div>`
        : "";

    const canAddToCart = inStock
        && cartSettings.enabled !== false
        && (productInfo.price || !cartSettings.hide_price_for_guest || !Store.isGuest);

    const addBtnHTML = canAddToCart
        ? `<button class="btn btn-primary" style="flex-grow:1;" onclick="addDetailItemToCart()">
               <i data-lucide="shopping-cart"></i> ${Store.t("btn_add_to_cart")}
           </button>`
        : `<button class="btn btn-primary disabled" disabled style="flex-grow:1;">${!inStock ? escapeHtml(Store.t("stock_out")) : Store.t("btn_add_to_cart")}</button>`;

    const wishlistHTML = wishlistEnabled
        ? `<button type="button" class="detail-wishlist-btn ${currentWished ? "wished" : ""}" id="detail-wishlist-btn" onclick="toggleDetailWishlist()" title="Wishlist">
               <i data-lucide="heart"></i>
           </button>`
        : "";

    const specs = (specifications && specifications.length)
        ? specifications
        : (bootstrap.specifications || []);

    const formatSpecLabel = raw => {
        if (!raw) return "";
        let text = stripHtml(raw).trim();
        const lower = text.toLowerCase();
        if (lower === "brand" || text === "الماركة") {
            return Store.t("filter_brand") || "Brand";
        }
        if (lower === "material" || text === "خامة" || text === "مادة") {
            return Store.t("filter_material") || "Material";
        }
        return text;
    };

    const renderSpecCell = s => {
        const lbl = escapeHtml(formatSpecLabel(s.label));
        const val = escapeHtml(stripHtml(s.value || s.description || ""));
        return `
            <div class="spec-matrix-cell" title="${lbl}: ${val}">
                <div class="spec-matrix-label">${lbl}</div>
                <div class="spec-matrix-value">${val}</div>
            </div>
        `;
    };

    let specsSectionHTML = "";
    if (specs.length > 0) {
        const cellsHTML = specs.map(renderSpecCell).join("");

        specsSectionHTML = `
            <div class="specs-section">
                <div class="specs-section-header">
                    <h3 class="specs-section-title">
                        <i data-lucide="cpu" style="width:16px;height:16px;color:var(--primary-blue);"></i>
                        ${Store.t("product_specifications")}
                    </h3>
                </div>
                <div class="specs-matrix-grid">
                    ${cellsHTML}
                </div>
            </div>
        `;
    }

    const thumbsHTML = uniqueImages.map((src, i) => `
        <div class="gallery-thumb ${i === 0 ? "active" : ""}" data-src="${encodeURI(src)}" onclick="updateMainDetailImage(this.dataset.src, this)">
            <img src="${escapeHtml(src)}" alt="View ${i + 1}" onerror="this.onerror=null;this.src='/assets/custom_webshop/images/placeholder.svg';">
        </div>
    `).join("");

    container.innerHTML = `
        <div class="detail-layout">
            <div class="detail-gallery">
                <div class="detail-main-img-box">
                    <img src="${escapeHtml(uniqueImages[0])}" alt="${escapeHtml(displayName)}" id="detail-main-image-element" class="detail-main-img" onerror="this.onerror=null;this.src='/assets/custom_webshop/images/placeholder.svg';">
                </div>
                ${uniqueImages.length > 1 ? `<div class="detail-gallery-thumbs">${thumbsHTML}</div>` : ""}
            </div>

            <div class="detail-meta-panel">
                <div class="detail-title-row" style="justify-content:flex-end;">
                    ${wishlistHTML}
                </div>
                <h1 class="detail-title">${escapeHtml(displayName)}</h1>

                <div class="detail-price-status">
                    <span class="detail-price">${escapeHtml(priceStr)}</span>
                    ${stockHTML ? `<div class="stock-indicator">${stockHTML}</div>` : ""}
                </div>

                ${rawDesc ? `<div class="detail-desc">${descriptionHtml}</div>` : ""}

                ${specsSectionHTML}

                <div class="detail-actions">
                    <div class="qty-spinner">
                        <button class="qty-btn" onclick="adjustDetailQty(-1)">−</button>
                        <input type="text" value="1" id="detail-qty-input" class="qty-val" readonly>
                        <button class="qty-btn" onclick="adjustDetailQty(1)">+</button>
                    </div>
                    ${addBtnHTML}
                </div>
            </div>
        </div>

        <div class="related-section" id="detail-recommended-section" style="display:none;">
            <h2 class="specs-table-title" style="font-size:1.5rem;margin-bottom:24px;">Recommended For You</h2>
            <div class="featured-grid" id="detail-recommended-grid"></div>
        </div>`;

    if (window.lucide) lucide.createIcons({ nodes: [container] });

    renderRecommendedProducts(bootstrap.recommended_items || []);
}

function renderRecommendedProducts(recommended) {
    const section = document.getElementById("detail-recommended-section");
    const grid = document.getElementById("detail-recommended-grid");
    if (!section || !grid) return;

    if (!recommended.length) {
        section.style.display = "none";
        return;
    }

    section.style.display = "";
    grid.innerHTML = recommended.map(p => {
        const pImg = p.image || p.website_item_thumbnail || p.website_image
            || "/assets/custom_webshop/images/placeholder.svg";
        const pName = p.website_item_name || p.item_code || "";
        const pPrice = p.formatted_price || "—";
        const pHref = Store.productLink({ route: p.route, item_code: p.item_code, name: p.item_code });
        const pDesc = stripHtml(p.description || "");
        const descHTML = pDesc ? `<p class="product-card-desc">${escapeHtml(pDesc)}</p>` : "";

        return `<div class="product-card">
            <div class="product-img-wrapper" onclick="window.location.href='${pHref}'">
                <img src="${escapeHtml(pImg)}" alt="${escapeHtml(pName)}" class="product-img" loading="lazy" onerror="this.onerror=null;this.src='/assets/custom_webshop/images/placeholder.svg';">
            </div>
            <div class="product-info">
                <h4 class="product-name" onclick="window.location.href='${pHref}'">${escapeHtml(pName)}</h4>
                ${descHTML}
                <div class="product-bottom" style="margin-top:12px;">
                    <span class="product-price">${escapeHtml(pPrice)}</span>
                    <button class="card-add-btn" onclick="event.stopPropagation();addToCartFromRelated('${escapeHtml(p.item_code)}')">
                        <i data-lucide="shopping-cart"></i>
                    </button>
                </div>
            </div>
        </div>`;
    }).join("");
    if (window.lucide) lucide.createIcons({ nodes: [grid] });
}

/* ── Wishlist ────────────────────────────────────────────────────────────── */
window.toggleDetailWishlist = function() {
    if (!wishlistEnabled || !currentItemCode) return;
    if (Store.isGuest) {
        window.location.href = "/login?redirect-to=" + encodeURIComponent(window.location.pathname + window.location.search);
        return;
    }

    const method = currentWished
        ? "webshop.webshop.doctype.wishlist.wishlist.remove_from_wishlist"
        : "webshop.webshop.doctype.wishlist.wishlist.add_to_wishlist";

    Store.call(method, { item_code: currentItemCode })
        .then(() => {
            currentWished = !currentWished;
            const btn = document.getElementById("detail-wishlist-btn");
            if (btn) btn.classList.toggle("wished", currentWished);
            Store.toast(currentWished ? "Added to wishlist" : "Removed from wishlist", "success");
        })
        .catch(err => Store.toast(err.message || Store.t("error_generic"), "error"));
};

/* ── Interactive controls ────────────────────────────────────────────────── */
window.adjustDetailQty = function(delta) {
    const input = document.getElementById("detail-qty-input");
    if (!input) return;
    let val = parseInt(input.value, 10) + delta;
    if (val < 1) val = 1;
    currentDetailQty = val;
    input.value = val;
};

window.updateMainDetailImage = function(src, el) {
    const mainImg = document.getElementById("detail-main-image-element");
    if (mainImg) mainImg.src = src;
    document.querySelectorAll(".gallery-thumb").forEach(t => t.classList.remove("active"));
    if (el) el.classList.add("active");
};

window.addDetailItemToCart = function() {
    if (!currentItemCode) return;
    const qty = parseInt(document.getElementById("detail-qty-input")?.value || "1", 10);
    // Guests may fill a basket; the account is asked for at the full form.
    Store.addToCart(currentItemCode, qty)
        .then(() => Store.toast(Store.t("toast_added_cart"), "success"))
        .catch(err => Store.toast(err.message || Store.t("error_generic"), "error"));
};

window.addToCartFromRelated = function(itemCode) {
    Store.addToCart(itemCode, 1)
        .then(() => Store.toast(Store.t("toast_added_cart"), "success"))
        .catch(err => Store.toast(err.message || Store.t("error_generic"), "error"));
};

/* ── Entry point ─────────────────────────────────────────────────────────── */
document.addEventListener("DOMContentLoaded", () => {
    Store.init();
    Store.initCartDrawer(() => Store.renderCartDrawer({
        loginRedirect: window.location.pathname + window.location.search,
    }));

    const itemName = window.ITEM_NAME || new URLSearchParams(window.location.search).get("item") || "";
    loadProductDetail(decodeURIComponent(itemName));

    if (window.lucide) lucide.createIcons();
});
