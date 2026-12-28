/* ==========================================================================
   CNCLeaders — Catalog / All Products Page Controller
   Depends on: store.js
   ========================================================================== */

let pageProducts = [];
let catalogViewMode = "grid";

let catalogPagination = { page: 1, size: 0, total: 0, totalPages: 0 };
let catalogQuery = {};
let catalogRequestSeq = 0;
let catalogSearchTimer = null;

// Currently active attribute filter: { attributeName: [value] } or {}
let activeAttributeFilter = {};
// Currently active tool family filter: null or string e.g. "SEM"
let activeToolFamilyFilter = null;
// Currently active material filter: null or string e.g. "C"
let activeMaterialFilter = null;

// Filter sections from custom_webshop.api.catalog_filters.get_catalog_filters
// (order, visibility, labels and folders are managed in /admin → Catalog Filters)
let cachedFilterSections = [];
// { sectionKey: Map(value -> admin label) } — used for options and chips
let filterLabelMaps = {};

const BRAND_ATTRIBUTE = "Brand - الماركة";

function getCatalogQueryArgs(extraArgs = {}) {
    return {
        field_filters: { ...(extraArgs.field_filters || {}) },
        attribute_filters: {
            ...activeAttributeFilter,
            ...(extraArgs.attribute_filters || {}),
        },
        search: document.getElementById("catalog-search")?.value?.trim() || null,
        sort: document.getElementById("sort-select")?.value || "default",
        item_group: extraArgs.item_group || null,
        tool_family: activeToolFamilyFilter || null,
        material: activeMaterialFilter || null,
    };
}

/* ── Build product card HTML ─────────────────────────────────────────────── */
function buildCatalogCard(item, mode) {
    const badgeHTML = "";
    const price = Store.productPrice(item);
    const img = item.image || item.website_image || "/assets/custom_webshop/images/placeholder.svg";
    const productHref = Store.productLink(item);
    const displayName = item.web_item_name || item.item_name || item.name || "";
    const rawDesc = Store.stripHtml(item.description || item.short_description || "");
    const descHTML = rawDesc ? `<p class="product-card-desc">${Store.escapeHtml(rawDesc)}</p>` : "";
    const brand = item.brand || "";
    const brandHTML = brand ? `<div class="product-meta-specs"><div class="spec-line"><span>${Store.t("filter_brand")}:</span><span style="font-weight:700;">${Store.escapeHtml(brand)}</span></div></div>` : "";
    const isOutOfStock = item.in_stock === false || item.in_stock === 0;
    const addBtn = isOutOfStock
        ? `<button class="card-add-btn is-disabled" disabled title="${Store.escapeAttr(Store.t("stock_out"))}"><i data-lucide="shopping-cart"></i></button>`
        : `<button class="card-add-btn" onclick="addToCartCatalog('${item.item_code || item.name}')" title="${Store.t("btn_add_to_cart")}"><i data-lucide="shopping-cart"></i></button>`;

    if (mode === "list") {
        const listAddBtn = isOutOfStock
            ? `<button class="btn btn-primary btn-sm disabled" disabled title="${Store.escapeAttr(Store.t("stock_out"))}"><i data-lucide="shopping-cart" style="width:16px;height:16px;margin-right:6px;display:inline-block;vertical-align:middle;"></i>${Store.t("btn_add_to_cart")}</button>`
            : `<button class="btn btn-primary btn-sm" onclick="addToCartCatalog('${item.item_code || item.name}')"><i data-lucide="shopping-cart" style="width:16px;height:16px;margin-right:6px;display:inline-block;vertical-align:middle;"></i>${Store.t("btn_add_to_cart")}</button>`;
        return `
        <div class="product-card list-layout${isOutOfStock ? " is-out-of-stock" : ""}">
            <div class="product-img-wrapper" onclick="window.location.href='${productHref}'">
                <img src="${img}" alt="${Store.escapeAttr(displayName)}" class="product-img" loading="lazy" onerror="this.onerror=null;this.src='/assets/custom_webshop/images/placeholder.svg';">
            </div>
            <div class="product-info-list">
                <div class="product-main-details">
                    <h3 class="product-name" onclick="window.location.href='${productHref}'">${Store.escapeHtml(displayName)}</h3>
                    <p class="product-desc-short">${Store.escapeHtml(rawDesc.substring(0, 220))}${rawDesc.length > 220 ? "..." : ""}</p>
                </div>
                <div class="product-specs-list">
                    <div class="product-meta-specs">
                        ${brand ? `<div class="spec-line"><span>${Store.t("filter_brand")}:</span><span style="font-weight:700;">${Store.escapeHtml(brand)}</span></div>` : ""}
                    </div>
                </div>
                <div class="product-actions-list">
                    <span class="product-price">${price}</span>
                    ${listAddBtn}
                </div>
            </div>
        </div>`;
    }

    return `
    <div class="product-card${isOutOfStock ? " is-out-of-stock" : ""}">
        <div class="product-img-wrapper" onclick="window.location.href='${productHref}'">
            <img src="${img}" alt="${Store.escapeAttr(displayName)}" class="product-img" loading="lazy" onerror="this.onerror=null;this.src='/assets/custom_webshop/images/placeholder.svg';">
            ${badgeHTML}
        </div>
        <div class="product-info">
            <h3 class="product-name" onclick="window.location.href='${productHref}'" title="${Store.escapeAttr(displayName)}">${Store.escapeHtml(displayName)}</h3>
            ${descHTML}
            ${brandHTML}
            <div class="product-bottom">
                <span class="product-price">${price}</span>
                ${addBtn}
            </div>
        </div>
    </div>`;
}

/* ── Render the product grid ─────────────────────────────────────────────── */
function renderCatalogGrid(products) {
    const grid = document.getElementById("catalog-product-grid");
    if (!grid) return;

    const countEl = document.getElementById("results-count-text");
    if (countEl) {
        const { page, size, total, totalPages } = catalogPagination;
        const from = (page - 1) * size + 1;
        countEl.textContent = totalPages > 1
            ? Store.t("catalog_results_range", { from, to: from + products.length - 1, total })
            : Store.t("catalog_results", { count: total });
    }

    if (!products.length) {
        grid.innerHTML = `
            <div class="catalog-empty-state">
                <div class="empty-icon-box"><i data-lucide="package-search"></i></div>
                <h3 class="empty-title">${Store.t("catalog_no_results")}</h3>
                <button class="btn btn-secondary btn-sm" onclick="resetAllCatalogFilters()">${Store.t("btn_reset_filters")}</button>
            </div>`;
        if (window.lucide) lucide.createIcons({ nodes: [grid] });
        return;
    }

    if (catalogViewMode === "list") {
        grid.classList.add("list-mode");
    } else {
        grid.classList.remove("list-mode");
    }

    grid.innerHTML = products.map(p => buildCatalogCard(p, catalogViewMode)).join("");
    if (window.lucide) lucide.createIcons({ nodes: [grid] });
}

/* ── Active Filter Chips ─────────────────────────────────────────────────── */
function renderActiveFilterChips() {
    const container = document.getElementById("active-filter-chips");
    const mobileBadge = document.getElementById("active-filters-count-badge");
    if (!container) return;

    const chips = [];

    // Search query chip
    const searchVal = document.getElementById("catalog-search")?.value?.trim();
    if (searchVal) {
        chips.push({
            type: "search",
            label: `${Store.t("filter_search")}: "${Store.escapeHtml(searchVal)}"`,
            clear: () => {
                const s = document.getElementById("catalog-search");
                if (s) s.value = "";
                renderActiveFilterChips();
                loadCatalogProducts();
            }
        });
    }

    // Tool family filter chips
    if (activeToolFamilyFilter) {
        const title = sectionTitleByKey("tool_family", Store.t("filter_tool_family"));
        activeToolFamilyFilter.split(",").forEach(tf => {
            chips.push({
                type: "tool_family",
                label: `${Store.escapeHtml(title)}: ${Store.escapeHtml(filterValueLabel("tool_family", tf))}`,
                clear: () => {
                    const box = findFilterInput("tool-family-filter", tf);
                    if (box) {
                        box.checked = false;
                        onToolFamilyCheckboxChange(box);
                    } else {
                        activeToolFamilyFilter = removeCsvValue(activeToolFamilyFilter, tf);
                        renderActiveFilterChips();
                        loadCatalogProducts();
                    }
                }
            });
        });
    }

    // Material filter chips
    if (activeMaterialFilter) {
        const title = sectionTitleByKey("material", Store.t("filter_material"));
        activeMaterialFilter.split(",").forEach(mat => {
            chips.push({
                type: "material",
                label: `${Store.escapeHtml(title)}: ${Store.escapeHtml(filterValueLabel("material", mat))}`,
                clear: () => {
                    const box = findFilterInput("material-filter", mat);
                    if (box) {
                        box.checked = false;
                        onMaterialCheckboxChange(box);
                    } else {
                        activeMaterialFilter = removeCsvValue(activeMaterialFilter, mat);
                        renderActiveFilterChips();
                        loadCatalogProducts();
                    }
                }
            });
        });
    }

    // Attribute & Brand chips
    for (const [attr, vals] of Object.entries(activeAttributeFilter)) {
        const isBrand = attr === BRAND_ATTRIBUTE;
        const sectionKey = sectionKeyForAttribute(attr);
        const attrLabel = sectionTitleByKey(sectionKey, isBrand ? Store.t("filter_brand") : attr);
        vals.forEach(val => {
            chips.push({
                type: "attr",
                label: `${Store.escapeHtml(attrLabel)}: ${Store.escapeHtml(filterValueLabel(sectionKey, val))}`,
                clear: () => {
                    if (isBrand) onBrandFilterChange("all");
                    else onAttributeFilterChange(attr, "all");
                    const r = [...document.querySelectorAll('#catalog-filter-sections input[type="radio"][value="all"]')]
                        .find(el => el.dataset.filterAttr === attr);
                    if (r) r.checked = true;
                }
            });
        });
    }

    // Update mobile filter badge
    if (mobileBadge) {
        if (chips.length > 0) {
            mobileBadge.textContent = chips.length;
            mobileBadge.style.display = "inline-flex";
        } else {
            mobileBadge.style.display = "none";
        }
    }

    if (!chips.length) {
        container.style.display = "none";
        container.innerHTML = "";
        return;
    }

    container.style.display = "flex";
    window._catalogChips = chips;

    container.innerHTML = `
        <span class="active-chips-label">${Store.t("filter_active")}</span>
        <div class="active-chips-list">
            ${chips.map((c, i) => `
                <div class="filter-chip">
                    <span>${c.label}</span>
                    <button type="button" class="filter-chip-remove" onclick="window._catalogChips[${i}].clear()" aria-label="Remove filter">
                        <i data-lucide="x"></i>
                    </button>
                </div>
            `).join("")}
            <button type="button" class="filter-chips-clear" onclick="resetAllCatalogFilters()">
                ${Store.t("filter_clear_all")}
            </button>
        </div>
    `;

    if (window.lucide) lucide.createIcons({ nodes: [container] });
}

/* ── Shared: render a filter option list with "View More" collapse ──────── */
const FILTER_VISIBLE_LIMIT = 6;

function renderFilterOptions(parentEl, htmlItems, groupName) {
    if (htmlItems.length <= FILTER_VISIBLE_LIMIT) {
        parentEl.innerHTML = htmlItems.join("");
        return;
    }

    const visible = htmlItems.slice(0, FILTER_VISIBLE_LIMIT);
    const hidden  = htmlItems.slice(FILTER_VISIBLE_LIMIT);
    const collapseId = `filter-more-${groupName}`;

    parentEl.innerHTML =
        visible.join("") +
        `<div class="filter-collapse-extra" id="${collapseId}" style="display:none;">` +
        hidden.join("") +
        `</div>` +
        `<button type="button" class="filter-view-more-btn" data-collapse="${collapseId}"
            onclick="toggleFilterCollapse(this)">
            ${Store.t("filter_view_more")} <i data-lucide="chevron-down" style="width:13px;height:13px;display:inline-block;vertical-align:middle;margin-left:3px;pointer-events:none;"></i>
        </button>`;

    if (window.lucide) lucide.createIcons({ nodes: [parentEl] });
}

window.toggleFilterCollapse = function(btn) {
    const collapseEl = document.getElementById(btn.dataset.collapse);
    if (!collapseEl) return;
    const isOpen = collapseEl.style.display === "flex";
    collapseEl.style.display = isOpen ? "none" : "flex";
    btn.innerHTML = isOpen
        ? `${Store.t("filter_view_more")} <i data-lucide="chevron-down" style="width:13px;height:13px;display:inline-block;vertical-align:middle;margin-left:3px;pointer-events:none;"></i>`
        : `${Store.t("filter_view_less")} <i data-lucide="chevron-up"   style="width:13px;height:13px;display:inline-block;vertical-align:middle;margin-left:3px;pointer-events:none;"></i>`;
    if (window.lucide) lucide.createIcons({ nodes: [btn] });
};

/* ── Filter Card Section Collapse Toggle ─────────────────────────────────── */
window.toggleSectionCollapse = function(headerEl) {
    const card = headerEl.closest(".filter-card");
    if (!card) return;
    const isCollapsed = card.classList.toggle("is-collapsed");
    const toggleBtn = card.querySelector(".filter-section-toggle");
    if (toggleBtn) {
        toggleBtn.textContent = isCollapsed ? "+" : "−";
    }
};

/* ── Filter section helpers (config from admin → Catalog Filters) ────────── */
function sectionKeyForAttribute(attr) {
    return attr === BRAND_ATTRIBUTE ? "brand" : `attr:${attr}`;
}

// Admin label → built-in label (materials keep their EN/AR names) → raw value.
function filterValueLabel(sectionKey, value) {
    const label = filterLabelMaps[sectionKey] && filterLabelMaps[sectionKey].get(value);
    if (label) return label;
    if (sectionKey === "material") return Store.materialLabel(value);
    return value;
}

function filterSectionTitle(section) {
    if (section.title) return section.title;
    if (section.type === "tool_family") return Store.t("filter_tool_family");
    if (section.type === "material") return Store.t("filter_material");
    if (section.type === "brand") return Store.t("filter_brand");
    return section.attribute || section.key;
}

function sectionTitleByKey(key, fallback) {
    const section = cachedFilterSections.find(s => s.key === key);
    return section ? filterSectionTitle(section) : fallback;
}

function findFilterInput(name, value) {
    return [...document.querySelectorAll(`#catalog-filter-sections input[name="${name}"]`)]
        .find(el => el.value === value) || null;
}

function removeCsvValue(csv, value) {
    const rest = (csv || "").split(",").filter(v => v && v !== value);
    return rest.length ? rest.join(",") : null;
}

function csvToUpperSet(csv) {
    return new Set(csv ? csv.split(",").map(v => v.trim().toUpperCase()).filter(Boolean) : []);
}

function checkboxOptionHTML(name, value, label, checked, extraAttrs = "") {
    return `
        <label class="checkbox-label">
            <input type="checkbox" name="${name}" value="${Store.escapeAttr(value)}" ${checked ? "checked" : ""} ${extraAttrs}>
            <span>${Store.escapeHtml(label)}</span>
        </label>`;
}

/* Cutting Tool: "All" + folders (collapsible, own checkbox) + loose tools */
function toolFamilyOptionItems(section) {
    const selected = csvToUpperSet(activeToolFamilyFilter);
    const items = [checkboxOptionHTML("tool-family-filter", "all", Store.t("filter_all"), !selected.size)];

    (section.folders || []).forEach(folder => {
        const fid = Store.escapeAttr(folder.id);
        const open = folder.values.some(v => selected.has(v.value.toUpperCase()));
        const children = folder.values.map(v => checkboxOptionHTML(
            "tool-family-filter", v.value, filterValueLabel(section.key, v.value),
            selected.has(v.value.toUpperCase()), `data-folder-id="${fid}"`
        )).join("");
        items.push(`
        <div class="filter-folder${open ? " is-open" : ""}" data-folder-id="${fid}">
            <div class="filter-folder-head">
                <label class="checkbox-label">
                    <input type="checkbox" class="tf-folder-cb" data-folder-id="${fid}">
                    <i data-lucide="folder" class="filter-folder-icon"></i>
                    <span>${Store.escapeHtml(folder.label)}</span>
                    <span class="filter-folder-count">${folder.values.length}</span>
                </label>
                <button type="button" class="filter-folder-toggle" aria-expanded="${open}" aria-label="${Store.escapeAttr(folder.label)}">
                    <i data-lucide="chevron-down"></i>
                </button>
            </div>
            <div class="filter-folder-children">${children}</div>
        </div>`);
    });

    section.values.forEach(v => items.push(checkboxOptionHTML(
        "tool-family-filter", v.value, filterValueLabel(section.key, v.value), selected.has(v.value.toUpperCase())
    )));
    return items;
}

function materialOptionItems(section) {
    const selected = csvToUpperSet(activeMaterialFilter);
    return [
        checkboxOptionHTML("material-filter", "all", Store.t("filter_all"), !selected.size),
        ...section.values.map(v => checkboxOptionHTML(
            "material-filter", v.value, filterValueLabel(section.key, v.value), selected.has(v.value.toUpperCase())
        )),
    ];
}

/* Brand and ERP attributes: single-select radios */
function radioOptionItems(section) {
    const isBrand = section.type === "brand";
    const attr = isBrand ? BRAND_ATTRIBUTE : section.attribute;
    const name = isBrand ? "brand-filter" : `attr-filter-${attr.replace(/\s+/g, "-")}`;
    const current = activeAttributeFilter[attr] ? activeAttributeFilter[attr][0] : "all";
    const radio = (value, label) => `
        <label class="checkbox-label">
            <input type="radio" name="${Store.escapeAttr(name)}" value="${Store.escapeAttr(value)}"
                data-filter-attr="${Store.escapeAttr(attr)}" ${current === value ? "checked" : ""}>
            <span>${Store.escapeHtml(label)}</span>
        </label>`;
    return [
        radio("all", isBrand ? Store.t("filter_all_brands") : Store.t("filter_all")),
        ...section.values.map(v => radio(v.value, filterValueLabel(section.key, v.value))),
    ];
}

/* ── Build the whole filter sidebar in the configured order ──────────────── */
function buildCatalogFilterSections(sections) {
    cachedFilterSections = Array.isArray(sections) ? sections : [];
    filterLabelMaps = {};
    cachedFilterSections.forEach(s => {
        const map = new Map();
        (s.values || []).forEach(v => map.set(v.value, v.label));
        (s.folders || []).forEach(f => f.values.forEach(v => map.set(v.value, v.label)));
        filterLabelMaps[s.key] = map;
    });

    const container = document.getElementById("catalog-filter-sections");
    if (!container) return;

    container.innerHTML = cachedFilterSections.map((s, idx) => `
        <div class="filter-card" id="filter-card-${idx}" data-section-key="${Store.escapeAttr(s.key)}">
            <div class="filter-header-row" onclick="toggleSectionCollapse(this)">
                <h3 class="filter-title">${Store.escapeHtml(filterSectionTitle(s))}</h3>
                <button type="button" class="filter-section-toggle" aria-label="Toggle Section">−</button>
            </div>
            <div class="filter-section-body">
                <div class="filter-options" id="filter-opts-${idx}"></div>
            </div>
        </div>`).join("");

    cachedFilterSections.forEach((s, idx) => {
        const optionsEl = document.getElementById(`filter-opts-${idx}`);
        if (!optionsEl) return;
        let items;
        if (s.type === "tool_family") items = toolFamilyOptionItems(s);
        else if (s.type === "material") items = materialOptionItems(s);
        else items = radioOptionItems(s);
        renderFilterOptions(optionsEl, items, `section-${idx}`);
    });

    syncToolFamilyFolders();
    if (window.lucide) lucide.createIcons({ nodes: [container] });
}

/* Folder checkbox = checked when all its tools are, "partial" when some are */
function syncToolFamilyFolders() {
    document.querySelectorAll("#catalog-filter-sections .tf-folder-cb").forEach(folderBox => {
        const kids = [...document.querySelectorAll(
            `#catalog-filter-sections input[name="tool-family-filter"][data-folder-id="${CSS.escape(folderBox.dataset.folderId)}"]`
        )];
        const n = kids.filter(k => k.checked).length;
        folderBox.checked = kids.length > 0 && n === kids.length;
        folderBox.indeterminate = n > 0 && n < kids.length;
    });
}

/* One delegated listener for every filter input (no inline handler strings) */
function initFilterSectionEvents() {
    const container = document.getElementById("catalog-filter-sections");
    if (!container) return;

    container.addEventListener("change", e => {
        const el = e.target;
        if (el.classList.contains("tf-folder-cb")) return onToolFamilyFolderChange(el);
        if (el.name === "tool-family-filter") return onToolFamilyCheckboxChange(el);
        if (el.name === "material-filter") return onMaterialCheckboxChange(el);
        if (el.type === "radio" && el.dataset.filterAttr) {
            const attr = el.dataset.filterAttr;
            if (attr === BRAND_ATTRIBUTE) onBrandFilterChange(el.value);
            else onAttributeFilterChange(attr, el.value);
        }
    });

    container.addEventListener("click", e => {
        const btn = e.target.closest(".filter-folder-toggle");
        if (!btn) return;
        e.preventDefault();
        const folder = btn.closest(".filter-folder");
        const open = folder.classList.toggle("is-open");
        btn.setAttribute("aria-expanded", String(open));
    });
}

window.onToolFamilyFolderChange = function(folderBox) {
    document.querySelectorAll(
        `#catalog-filter-sections input[name="tool-family-filter"][data-folder-id="${CSS.escape(folderBox.dataset.folderId)}"]`
    ).forEach(cb => { cb.checked = folderBox.checked; });
    onToolFamilyCheckboxChange(folderBox);
};

/* ── Attribute filter change → server re-fetch ────────────────────────────── */
window.onAttributeFilterChange = function(attrName, value) {
    if (value === "all") {
        delete activeAttributeFilter[attrName];
    } else {
        activeAttributeFilter[attrName] = [value];
    }
    renderActiveFilterChips();
    loadCatalogProducts();
};

window.onBrandFilterChange = function(value) {
    if (value === "all") {
        delete activeAttributeFilter["Brand - الماركة"];
    } else {
        activeAttributeFilter["Brand - الماركة"] = [value];
    }
    renderActiveFilterChips();
    loadCatalogProducts();
};

window.onToolFamilyCheckboxChange = function(changedBox) {
    const allBox = document.querySelector('input[name="tool-family-filter"][value="all"]');

    if (changedBox.value === "all") {
        document.querySelectorAll('input[name="tool-family-filter"]').forEach(cb => {
            cb.checked = cb.value === "all" ? changedBox.checked : false;
        });
    } else {
        if (allBox) allBox.checked = false;
    }

    const checked = [...document.querySelectorAll('input[name="tool-family-filter"]:checked')]
        .map(cb => cb.value)
        .filter(v => v !== "all");

    activeToolFamilyFilter = checked.length ? checked.join(",") : null;

    if (!activeToolFamilyFilter && allBox) allBox.checked = true;

    syncToolFamilyFolders();
    renderActiveFilterChips();
    loadCatalogProducts();
};

window.onMaterialCheckboxChange = function(changedBox) {
    const allBox = document.querySelector('input[name="material-filter"][value="all"]');

    if (changedBox.value === "all") {
        document.querySelectorAll('input[name="material-filter"]').forEach(cb => {
            cb.checked = cb.value === "all" ? changedBox.checked : false;
        });
    } else {
        if (allBox) allBox.checked = false;
    }

    const checked = [...document.querySelectorAll('input[name="material-filter"]:checked')]
        .map(cb => cb.value)
        .filter(v => v !== "all");

    activeMaterialFilter = checked.length ? checked.join(",") : null;

    if (!activeMaterialFilter && allBox) allBox.checked = true;

    renderActiveFilterChips();
    loadCatalogProducts();
};

/* ── Reset all filters helper ────────────────────────────────────────────── */
window.resetAllCatalogFilters = function() {
    const searchInput = document.getElementById("catalog-search");
    if (searchInput) searchInput.value = "";
    const sortSelect = document.getElementById("sort-select");
    if (sortSelect) sortSelect.value = "default";

    document.querySelectorAll('[name^="attr-filter-"]').forEach(radio => {
        if (radio.value === "all") radio.checked = true;
    });
    const allBrandRadio = document.querySelector('input[name="brand-filter"][value="all"]');
    if (allBrandRadio) allBrandRadio.checked = true;

    document.querySelectorAll('input[name="tool-family-filter"]').forEach(cb => {
        cb.checked = cb.value === "all";
    });
    document.querySelectorAll('input[name="material-filter"]').forEach(cb => {
        cb.checked = cb.value === "all";
    });
    syncToolFamilyFolders();

    activeAttributeFilter = {};
    activeToolFamilyFilter = null;
    activeMaterialFilter = null;

    renderActiveFilterChips();
    loadCatalogProducts({});
};

function writeCatalogUrl(query) {
    const params = new URLSearchParams();
    if (query.search) params.set("search", query.search);
    if (query.item_group) params.set("item_group", query.item_group);
    if (query.tool_family) params.set("tool_families", query.tool_family);
    if (query.material) params.set("materials", query.material);
    for (const [attr, values] of Object.entries(query.attribute_filters || {})) {
        if (attr === "Brand - الماركة") {
            params.set("brand", values[0]);
        } else {
            params.append("attribute", attr);
            params.append("value", values[0]);
        }
    }
    if (query.sort && query.sort !== "default") params.set("sort", query.sort);
    if (query.page > 1) params.set("page", query.page);

    const qs = params.toString();
    history.replaceState(null, "", qs ? `?${qs}` : window.location.pathname);
}

function loadCatalogProducts(queryArgs = {}, page = 1) {
    clearTimeout(catalogSearchTimer);
    catalogQuery = { ...getCatalogQueryArgs(queryArgs), page };
    loadCatalogPage();
}

function loadCatalogPage() {
    const grid = document.getElementById("catalog-product-grid");
    if (grid) grid.innerHTML = `<div style="grid-column:1/-1;text-align:center;padding:48px;color:var(--text-muted);" data-i18n="loading">${Store.t("loading")}</div>`;

    const requestId = ++catalogRequestSeq;
    const query = catalogQuery;
    writeCatalogUrl(query);

    Store.call("custom_webshop.api.catalog.get_catalog_products", {
        tool_family: query.tool_family || null,
        material: query.material || null,
        item_group: query.item_group || null,
        attribute_filters: JSON.stringify(query.attribute_filters || {}),
        field_filters: JSON.stringify(query.field_filters || {}),
        search: query.search || null,
        sort: query.sort,
        page: query.page,
    }).then(data => {
        if (requestId !== catalogRequestSeq) return;
        const { items, page, size, total, totalPages } = data;
        pageProducts = items;
        catalogPagination = { page, size, total, totalPages };
        if (page !== query.page) {
            catalogQuery = { ...query, page };
            writeCatalogUrl(catalogQuery);
        }
        renderCatalogGrid(pageProducts);
        renderCatalogPagination();
    }).catch(err => {
        if (requestId !== catalogRequestSeq) return;
        console.error("Catalog load failed:", err);
        if (grid) grid.innerHTML = `<div style="grid-column:1/-1;text-align:center;padding:48px;color:var(--text-muted);">${Store.t("error_generic")}</div>`;
        const pager = document.getElementById("catalog-pagination");
        if (pager) pager.style.display = "none";
    });
}

function getCatalogPageItems(current, totalPages) {
    const items = [];
    for (let p = 1; p <= totalPages; p++) {
        if (p === 1 || p === totalPages || Math.abs(p - current) <= 1) {
            items.push(p);
        } else if (items[items.length - 1] !== "…") {
            items.push("…");
        }
    }
    return items;
}

function renderCatalogPagination() {
    const pager = document.getElementById("catalog-pagination");
    if (!pager) return;

    const { page, totalPages } = catalogPagination;
    if (totalPages <= 1) {
        pager.style.display = "none";
        pager.innerHTML = "";
        return;
    }

    const pageButtons = getCatalogPageItems(page, totalPages).map(p => {
        if (p === "…") return `<span class="pagination-ellipsis" aria-hidden="true">…</span>`;
        const current = p === page;
        return `<button type="button" class="pagination-btn${current ? " active" : ""}" onclick="goToCatalogPage(${p})"
            aria-label="${Store.t("pagination_page", { page: p })}"${current ? ' aria-current="page"' : ""}>${p}</button>`;
    }).join("");

    pager.setAttribute("aria-label", Store.t("pagination_label"));
    pager.innerHTML = `
        <button type="button" class="pagination-btn" onclick="goToCatalogPage(${page - 1})"
            aria-label="${Store.t("pagination_prev")}" title="${Store.t("pagination_prev")}"${page <= 1 ? " disabled" : ""}>
            <i data-lucide="chevron-left"></i>
        </button>
        ${pageButtons}
        <button type="button" class="pagination-btn" onclick="goToCatalogPage(${page + 1})"
            aria-label="${Store.t("pagination_next")}" title="${Store.t("pagination_next")}"${page >= totalPages ? " disabled" : ""}>
            <i data-lucide="chevron-right"></i>
        </button>`;
    pager.style.display = "flex";
    if (window.lucide) lucide.createIcons({ nodes: [pager] });
}

window.goToCatalogPage = function(page) {
    if (page === catalogQuery.page) return;
    catalogQuery = { ...catalogQuery, page };
    loadCatalogPage();
    document.querySelector(".catalog-content")?.scrollIntoView({ behavior: "smooth", block: "start" });
    document.getElementById("results-count-text")?.focus({ preventScroll: true });
};

/* ── Add to cart ─────────────────────────────────────────────────────────── */
window.addToCartCatalog = function(itemCode) {
    // Guests may fill a basket; the account is asked for at the full form.
    Store.addToCart(itemCode, 1)
        .then(() => Store.toast(Store.t("toast_added_cart"), "success"))
        .catch(err => Store.toast(err.message || Store.t("error_generic"), "error"));
};

/* ── View toggle ─────────────────────────────────────────────────────────── */
function updateViewToggleSlider(mode) {
    const slider = document.getElementById("toggle-slider");
    if (!slider) return;
    const isRtl = document.documentElement.getAttribute("dir") === "rtl" || Store.lang === "ar";
    if (mode === "list") {
        slider.style.transform = isRtl ? "translateX(-100%)" : "translateX(100%)";
    } else {
        slider.style.transform = "translateX(0)";
    }
}

function initViewToggle() {
    const gridBtn = document.getElementById("grid-toggle-btn");
    const listBtn = document.getElementById("list-toggle-btn");

    const savedMode = localStorage.getItem("cnc_catalog_view_mode") || "grid";
    catalogViewMode = savedMode;
    if (savedMode === "list") {
        gridBtn?.classList.remove("active");
        listBtn?.classList.add("active");
    }
    updateViewToggleSlider(savedMode);

    gridBtn?.addEventListener("click", () => {
        catalogViewMode = "grid";
        localStorage.setItem("cnc_catalog_view_mode", "grid");
        gridBtn.classList.add("active");
        listBtn?.classList.remove("active");
        updateViewToggleSlider("grid");
        renderCatalogGrid(pageProducts);
    });

    listBtn?.addEventListener("click", () => {
        catalogViewMode = "list";
        localStorage.setItem("cnc_catalog_view_mode", "list");
        listBtn.classList.add("active");
        gridBtn?.classList.remove("active");
        updateViewToggleSlider("list");
        renderCatalogGrid(pageProducts);
    });
}

/* ── Mobile Filter Modal ─────────────────────────────────────────────────── */
window.openCatalogFilterModal = function() {
    const sidebar = document.getElementById("catalog-sidebar");
    const overlay = document.getElementById("catalog-sidebar-overlay");
    sidebar?.classList.add("mobile-open");
    overlay?.classList.add("active");
    document.body.style.overflow = "hidden";
};

window.closeCatalogFilterModal = function() {
    const sidebar = document.getElementById("catalog-sidebar");
    const overlay = document.getElementById("catalog-sidebar-overlay");
    sidebar?.classList.remove("mobile-open");
    overlay?.classList.remove("active");
    document.body.style.overflow = "";
};

function initMobileFilterDrawer() {
    const triggerBtn = document.getElementById("mobile-filter-btn");
    const closeBtn = document.getElementById("sidebar-close-btn");
    const overlay = document.getElementById("catalog-sidebar-overlay");

    triggerBtn?.addEventListener("click", window.openCatalogFilterModal);
    closeBtn?.addEventListener("click", window.closeCatalogFilterModal);
    overlay?.addEventListener("click", window.closeCatalogFilterModal);
}

/* ── Re-render all filters and products on language switch ───────────────── */
function reRenderCatalogOnLangSwitch() {
    buildCatalogFilterSections(cachedFilterSections);
    updateViewToggleSlider(catalogViewMode);
    renderActiveFilterChips();
    renderCatalogGrid(pageProducts);
    renderCatalogPagination();
}

/* ── Entry point ─────────────────────────────────────────────────────────── */
document.addEventListener("DOMContentLoaded", () => {
    Store.init();
    Store.initCartDrawer(() => Store.renderCartDrawer({ loginRedirect: "/catalog" }));
    initViewToggle();
    initMobileFilterDrawer();
    initFilterSectionEvents();

    // Wire local filter inputs
    document.getElementById("catalog-search")?.addEventListener("input", () => {
        renderActiveFilterChips();
        clearTimeout(catalogSearchTimer);
        catalogSearchTimer = setTimeout(() => loadCatalogProducts(), 300);
    });
    document.getElementById("sort-select")?.addEventListener("change", () => loadCatalogProducts());
    document.getElementById("clear-filters-btn")?.addEventListener("click", () => resetAllCatalogFilters());

    // Read URL params for initial filters.
    const urlParams = new URLSearchParams(window.location.search);
    const itemGroup    = urlParams.get("item_group");
    const brand        = urlParams.get("brand");
    const toolFamily   = urlParams.get("tool_family");
    const material     = urlParams.get("material");
    const toolFamilies = urlParams.get("tool_families"); // e.g. "SEM,FEM,EM"
    const materials    = urlParams.get("materials");     // e.g. "HSS,C,CW,TCT"
    const searchParam  = urlParams.get("search");
    const sortParam    = urlParams.get("sort");
    const pageParam    = parseInt(urlParams.get("page"), 10) || 1;

    if (searchParam) {
        const searchInput = document.getElementById("catalog-search");
        if (searchInput) searchInput.value = searchParam;
    }
    const sortSelect = document.getElementById("sort-select");
    if (sortSelect && [...sortSelect.options].some(o => o.value === sortParam)) {
        sortSelect.value = sortParam;
    }

    const queryArgs = {};
    if (itemGroup) queryArgs.item_group = itemGroup;
    const attrValues = urlParams.getAll("value");
    urlParams.getAll("attribute").forEach((name, i) => {
        if (name && attrValues[i]) activeAttributeFilter[name] = [attrValues[i]];
    });
    if (brand) activeAttributeFilter[BRAND_ATTRIBUTE] = [brand];

    if (toolFamilies)    activeToolFamilyFilter = toolFamilies;
    else if (toolFamily) activeToolFamilyFilter = toolFamily;

    if (materials)     activeMaterialFilter = materials;
    else if (material) activeMaterialFilter = material;

    // Sidebar filters: one call returns all sections in the admin-configured
    // order with labels and folders. Builders pre-check values from the URL.
    Store.call("custom_webshop.api.catalog_filters.get_catalog_filters")
        .then(sections => {
            buildCatalogFilterSections(sections || []);
            renderActiveFilterChips();
        })
        .catch(err => console.error("Catalog filters failed to load:", err));

    loadCatalogProducts(queryArgs, pageParam);

    // Live re-render on language switch
    window.addEventListener("cnc_language_changed", () => {
        reRenderCatalogOnLangSwitch();
    });
});
