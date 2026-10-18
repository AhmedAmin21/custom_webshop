/* ==========================================================================
   CNCLeaders — Admin: Catalog Filters Manager
   Controls catalog sidebar filters: enable/disable, customer labels,
   custom cutting tools & materials, tool folders, and section ordering.
   ========================================================================== */

let adminCatalogSections = [];
let adminFilterSearchTerms = {}; // { sectionKey: searchTerm }
let adminExpandedSections = new Set(); // set of expanded section keys

window.loadAdminCatalogFilters = function() {
    const container = document.getElementById("admin-catalog-filters-list");
    if (container) container.innerHTML = `<p style="color:var(--text-muted);">Loading catalog filters…</p>`;

    Store.call("custom_webshop.api.catalog_filters.get_catalog_filter_admin_config")
        .then(sections => {
            adminCatalogSections = Array.isArray(sections) ? sections : [];
            // By default expand the first section if none is expanded
            if (!adminExpandedSections.size && adminCatalogSections.length > 0) {
                adminExpandedSections.add(adminCatalogSections[0].key);
            }
            renderAdminCatalogFilters();
        })
        .catch(err => {
            if (container) {
                container.innerHTML = `<p style="color:#EF4444;">Failed to load catalog filters: ${Store.escapeHtml(err.message || "Error")}</p>`;
            }
        });
};

function renderAdminCatalogFilters() {
    const container = document.getElementById("admin-catalog-filters-list");
    if (!container) return;

    if (!adminCatalogSections.length) {
        container.innerHTML = `<p style="color:var(--text-muted);">No filter sections available.</p>`;
        return;
    }

    container.innerHTML = adminCatalogSections.map((sec, secIdx) => {
        const isExpanded = adminExpandedSections.has(sec.key);
        const isUpDisabled = secIdx === 0 ? "disabled" : "";
        const isDownDisabled = secIdx === adminCatalogSections.length - 1 ? "disabled" : "";
        const totalValues = (sec.values || []).length;
        const enabledValues = (sec.values || []).filter(v => v.enabled).length;

        let typeBadge = sec.type;
        if (sec.type === "tool_family") typeBadge = "Cutting Tool";
        else if (sec.type === "material") typeBadge = "Material";
        else if (sec.type === "brand") typeBadge = "Brand";
        else if (sec.type === "attribute") typeBadge = "Attribute";

        // Check if value search filter is active for this section
        const searchVal = (adminFilterSearchTerms[sec.key] || "").toLowerCase().trim();
        const filteredValues = (sec.values || []).filter(v => {
            if (!searchVal) return true;
            return v.value.toLowerCase().includes(searchVal) || (v.label && v.label.toLowerCase().includes(searchVal));
        });

        // Folder lookup map for tool_family
        const toolFolderMap = {};
        const toolFolderIdMap = {};
        if (sec.folders) {
            sec.folders.forEach(f => {
                (f.values || []).forEach(val => {
                    toolFolderMap[val] = f.label || "Folder";
                    toolFolderIdMap[val] = f.id;
                });
            });
        }

        return `
        <div class="admin-filter-section-card ${!sec.enabled ? "is-disabled" : ""} ${isExpanded ? "is-expanded" : ""}" data-section-idx="${secIdx}">
            <div class="admin-filter-section-header">
                <div class="admin-filter-section-title-wrap">
                    <label style="display:flex;align-items:center;gap:8px;cursor:pointer;margin:0;">
                        <input type="checkbox" class="sec-enabled-toggle" data-sec-idx="${secIdx}" ${sec.enabled ? "checked" : ""} style="width:17px;height:17px;accent-color:var(--primary-blue);" title="Enable or disable this entire filter">
                    </label>
                    <span class="admin-filter-type-badge">${Store.escapeHtml(typeBadge)}</span>
                    <strong style="font-size:0.95rem;color:var(--text-main);">${Store.escapeHtml(sec.name)}</strong>
                    <span class="admin-filter-count-badge" title="${enabledValues} enabled of ${totalValues} total">${enabledValues}/${totalValues}</span>
                </div>

                <div style="display:flex;align-items:center;gap:8px;flex-shrink:0;">
                    <div style="display:flex;gap:4px;">
                        <button type="button" class="btn btn-secondary btn-sm sec-reorder-btn" data-sec-idx="${secIdx}" data-dir="up" ${isUpDisabled} title="Move Filter Section Up">
                            <i data-lucide="arrow-up" style="width:14px;height:14px;"></i>
                        </button>
                        <button type="button" class="btn btn-secondary btn-sm sec-reorder-btn" data-sec-idx="${secIdx}" data-dir="down" ${isDownDisabled} title="Move Filter Section Down">
                            <i data-lucide="arrow-down" style="width:14px;height:14px;"></i>
                        </button>
                    </div>
                    <button type="button" class="btn btn-secondary btn-sm sec-expand-btn" data-sec-idx="${secIdx}" style="padding:6px 12px;font-weight:600;display:flex;align-items:center;gap:6px;">
                        <span>${isExpanded ? "Collapse" : "Edit Values"}</span>
                        <i data-lucide="${isExpanded ? "chevron-up" : "chevron-down"}" style="width:14px;height:14px;"></i>
                    </button>
                </div>
            </div>

            <!-- Collapsible Body -->
            <div class="admin-filter-body">
                <!-- Section Title Override Input -->
                <div style="display:flex;align-items:center;gap:12px;margin-bottom:16px;padding-bottom:14px;border-bottom:1px dashed var(--border-subtle);flex-wrap:wrap;">
                    <div style="flex:1;min-width:240px;">
                        <label style="font-size:0.8rem;font-weight:600;color:var(--text-muted);display:block;margin-bottom:4px;">Custom Section Heading / Label</label>
                        <input type="text" class="form-input sec-title-input" data-sec-idx="${secIdx}" value="${Store.escapeAttr(sec.title || "")}" placeholder="Default heading: ${Store.escapeAttr(sec.name)}" style="height:34px;font-size:0.875rem;">
                    </div>
                    <div style="font-size:0.75rem;color:var(--text-muted);max-width:320px;">
                        Leave empty to use the standard default title ("${Store.escapeHtml(sec.name)}").
                    </div>
                </div>

                ${renderSectionFoldersPanel(sec, secIdx, toolFolderMap)}
                ${renderAddCustomValueForm(sec, secIdx)}

                <!-- Search and Values Table -->
                <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;gap:12px;flex-wrap:wrap;">
                    <h5 style="margin:0;font-size:0.875rem;font-weight:700;color:var(--text-main);">Filter Values &amp; Labels (${sec.values ? sec.values.length : 0})</h5>
                    <div style="position:relative;width:220px;">
                        <input type="text" class="form-input sec-val-search-input" data-sec-key="${Store.escapeAttr(sec.key)}" placeholder="Search values…" value="${Store.escapeAttr(adminFilterSearchTerms[sec.key] || "")}" style="height:32px;padding-left:28px;font-size:0.8rem;">
                        <i data-lucide="search" style="position:absolute;left:8px;top:8px;width:14px;height:14px;color:var(--text-muted);pointer-events:none;"></i>
                    </div>
                </div>

                <div class="table-responsive" style="max-height:420px;overflow-y:auto;border:1px solid var(--border-subtle);border-radius:6px;">
                    <table class="admin-filter-values-table">
                        <thead>
                            <tr>
                                <th style="width:70px;">Status</th>
                                <th style="width:130px;">Original (ERP)</th>
                                <th style="width:170px;">Search Value</th>
                                <th>Display Label to Customer</th>
                                <th style="width:160px;">Folder / Origin</th>
                                <th style="width:60px;text-align:center;">Action</th>
                            </tr>
                        </thead>
                        <tbody>
                            ${filteredValues.length ? filteredValues.map(v => {
                                const realIdx = sec.values.findIndex(item => item.value === v.value);
                                const currentSearchVal = v.search_value || v.value;
                                const isModified = v.search_value && v.search_value !== v.value;
                                return `
                                <tr style="${!v.enabled ? "opacity:0.6;background:var(--bg-subtle,#f8fafc);" : ""}">
                                    <td>
                                        <label style="display:flex;align-items:center;gap:6px;cursor:pointer;margin:0;font-size:0.8rem;">
                                            <input type="checkbox" class="val-enabled-toggle" data-sec-idx="${secIdx}" data-val-idx="${realIdx}" ${v.enabled ? "checked" : ""} style="width:15px;height:15px;accent-color:var(--primary-blue);">
                                            <span>${v.enabled ? "On" : "Off"}</span>
                                        </label>
                                    </td>
                                    <td>
                                        <code style="font-weight:700;font-size:0.82rem;padding:2px 6px;background:rgba(0,0,0,0.06);border-radius:4px;color:var(--text-muted);">${Store.escapeHtml(v.value)}</code>
                                    </td>
                                    <td>
                                        <input type="text" class="form-input val-search-input" data-sec-idx="${secIdx}" data-val-idx="${realIdx}" value="${Store.escapeAttr(currentSearchVal)}" placeholder="${Store.escapeAttr(v.value)}" style="height:30px;font-size:0.85rem;padding:4px 8px;font-family:monospace;font-weight:600;color:var(--primary-blue);" title="Value used in search query">
                                    </td>
                                    <td>
                                        <input type="text" class="form-input val-label-input" data-sec-idx="${secIdx}" data-val-idx="${realIdx}" value="${Store.escapeAttr(v.label || "")}" placeholder="${Store.escapeAttr(currentSearchVal)}" style="height:30px;font-size:0.85rem;padding:4px 8px;" title="Label shown to customer">
                                    </td>
                                    <td>
                                        ${sec.type === "tool_family" ? `
                                            <div style="display:flex;align-items:center;gap:6px;">
                                                <select class="form-input tool-folder-assign-select" data-sec-idx="${secIdx}" data-tool-val="${Store.escapeAttr(v.value)}" style="height:28px;font-size:0.78rem;padding:2px 6px;max-width:140px;background:var(--bg-subtle,#f8fafc);" title="Assign to folder">
                                                    <option value="">(No folder)</option>
                                                    ${(sec.folders || []).map(f => `
                                                        <option value="${Store.escapeAttr(f.id)}" ${f.id === toolFolderIdMap[v.value] ? "selected" : ""}>
                                                            📁 ${Store.escapeHtml(f.label)}
                                                        </option>
                                                    `).join("")}
                                                </select>
                                                ${v.custom ? `<span style="font-size:0.7rem;font-weight:700;color:#10B981;background:rgba(16,185,129,0.1);padding:1px 5px;border-radius:4px;" title="Custom Value">Custom</span>` : ""}
                                            </div>
                                        ` : (v.custom ? `<span style="font-size:0.75rem;font-weight:700;color:#10B981;background:rgba(16,185,129,0.1);padding:2px 6px;border-radius:4px;">Custom</span>` : `<span style="font-size:0.75rem;color:var(--text-muted);">Standard</span>`)}
                                    </td>
                                    <td style="text-align:center;">
                                        ${v.custom ? `
                                            <button type="button" class="btn btn-secondary btn-sm val-delete-btn" data-sec-idx="${secIdx}" data-val-idx="${realIdx}" title="Delete Custom Value" style="color:#EF4444;padding:4px 8px;">
                                                <i data-lucide="trash-2" style="width:14px;height:14px;"></i>
                                            </button>
                                        ` : (isModified ? `
                                            <button type="button" class="btn btn-secondary btn-sm val-reset-btn" data-sec-idx="${secIdx}" data-val-idx="${realIdx}" title="Reset Search Value to Default (${Store.escapeAttr(v.value)})" style="padding:4px 8px;color:var(--text-muted);">
                                                <i data-lucide="rotate-ccw" style="width:13px;height:13px;"></i>
                                            </button>
                                        ` : `—`)}
                                    </td>
                                </tr>`;
                            }).join("") : `
                                <tr>
                                    <td colspan="5" style="text-align:center;padding:20px;color:var(--text-muted);">
                                        No values matching "${Store.escapeHtml(searchVal)}"
                                    </td>
                                </tr>
                            `}
                        </tbody>
                    </table>
                </div>
            </div>
        </div>`;
    }).join("");

    if (window.lucide) lucide.createIcons({ nodes: [container] });
    bindAdminCatalogFilterEvents();
}

/* ── Folders Manager (for Cutting Tools only) ────────────────────────────── */
function renderSectionFoldersPanel(sec, secIdx, toolFolderMap = {}) {
    if (sec.type !== "tool_family") return "";

    const folders = sec.folders || [];
    const allTools = (sec.values || []).map(v => v.value);

    return `
    <div style="background:var(--bg-subtle,#f8fafc);border:1px solid var(--border-subtle);border-radius:8px;padding:14px;margin-bottom:16px;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
            <div style="display:flex;align-items:center;gap:8px;">
                <i data-lucide="folder" style="width:16px;height:16px;color:var(--primary-blue);"></i>
                <strong style="font-size:0.9rem;">Cutting Tool Folders</strong>
                <span class="admin-filter-count-badge">${folders.length}</span>
            </div>
            <button type="button" class="btn btn-secondary btn-sm" id="toggle-add-folder-form-btn" style="padding:4px 10px;font-size:0.8rem;gap:4px;display:flex;align-items:center;">
                <i data-lucide="folder-plus" style="width:14px;height:14px;"></i> Create Folder
            </button>
        </div>

        <!-- Create Folder Form (collapsible) -->
        <div id="add-folder-form-wrap" style="display:none;padding:12px;background:var(--bg-card,#fff);border:1px solid var(--border-subtle);border-radius:6px;margin-bottom:14px;">
            <h6 style="margin:0 0 8px;font-size:0.85rem;font-weight:700;">New Folder</h6>
            <div style="display:flex;gap:10px;margin-bottom:10px;flex-wrap:wrap;">
                <input type="text" id="new-folder-name" class="form-input" placeholder="e.g. Drilling Tools" style="flex:1;min-width:180px;height:32px;font-size:0.85rem;">
                <button type="button" class="btn btn-primary btn-sm" id="submit-create-folder-btn" data-sec-idx="${secIdx}" style="padding:6px 14px;">
                    Save Folder
                </button>
                <button type="button" class="btn btn-secondary btn-sm" id="cancel-create-folder-btn" style="padding:6px 10px;">
                    Cancel
                </button>
            </div>
            <p style="font-size:0.75rem;color:var(--text-muted);margin:0 0 6px;">Select tools to include in this folder (optional — tools can also be added after saving):</p>
            <div style="max-height:140px;overflow-y:auto;display:grid;grid-template-columns:repeat(auto-fill,minmax(110px,1fr));gap:6px;padding:6px;border:1px solid var(--border-subtle);border-radius:4px;background:var(--bg-subtle,#f8fafc);" id="new-folder-tool-checkboxes">
                ${allTools.map(t => `
                    <label style="display:flex;align-items:center;gap:6px;font-size:0.8rem;cursor:pointer;">
                        <input type="checkbox" class="new-folder-tool-cb" value="${Store.escapeAttr(t)}">
                        <code>${Store.escapeHtml(t)}</code>
                    </label>
                `).join("")}
            </div>
        </div>

        <!-- Existing Folders List -->
        ${folders.length ? `
            <div style="display:flex;flex-direction:column;gap:8px;">
                ${folders.map((f, fIdx) => {
                    const currentSet = new Set(f.values || []);
                    const availableTools = allTools.filter(t => !currentSet.has(t));
                    return `
                    <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;padding:8px 12px;background:var(--bg-card,#fff);border:1px solid var(--border-subtle);border-radius:6px;flex-wrap:wrap;">
                        <div style="display:flex;align-items:center;gap:10px;flex:1;min-width:200px;">
                            <label style="display:flex;align-items:center;gap:6px;margin:0;cursor:pointer;">
                                <input type="checkbox" class="folder-enabled-toggle" data-sec-idx="${secIdx}" data-f-idx="${fIdx}" ${f.enabled ? "checked" : ""} style="width:15px;height:15px;accent-color:var(--primary-blue);" title="Enable or disable this folder in catalog">
                            </label>
                            <input type="text" class="form-input folder-label-input" data-sec-idx="${secIdx}" data-f-idx="${fIdx}" value="${Store.escapeAttr(f.label)}" style="height:30px;font-size:0.85rem;font-weight:600;max-width:220px;" placeholder="Folder Name">
                            <span class="admin-filter-count-badge" title="${(f.values || []).length} tools">${(f.values || []).length} tools</span>
                        </div>

                        <!-- Tools chips / pills in this folder -->
                        <div style="display:flex;align-items:center;gap:4px;flex-wrap:wrap;flex:2;">
                            ${(f.values || []).map((toolVal) => `
                                <span class="admin-folder-pill" style="font-size:0.75rem;padding:2px 6px;">
                                    <code>${Store.escapeHtml(toolVal)}</code>
                                    <button type="button" class="remove-tool-from-folder-btn" data-sec-idx="${secIdx}" data-f-idx="${fIdx}" data-tool-val="${Store.escapeAttr(toolVal)}" style="border:none;background:transparent;cursor:pointer;color:var(--text-muted);padding:0;" title="Remove from folder">×</button>
                                </span>
                            `).join("")}

                            <div style="display:inline-flex;align-items:center;margin-left:4px;">
                                <select class="form-input add-tool-to-folder-select" data-sec-idx="${secIdx}" data-f-idx="${fIdx}" style="height:26px;font-size:0.75rem;padding:1px 6px;max-width:160px;background:var(--bg-subtle,#f8fafc);border-style:dashed;cursor:pointer;" title="Add tool to this folder">
                                    <option value="">+ Add tool…</option>
                                    ${availableTools.length ? availableTools.map(t => {
                                        const other = toolFolderMap[t];
                                        return `<option value="${Store.escapeAttr(t)}">${Store.escapeHtml(t)}${other ? ` (in ${Store.escapeHtml(other)})` : ""}</option>`;
                                    }).join("") : `<option value="" disabled>All tools added</option>`}
                                </select>
                            </div>
                        </div>

                        <div style="display:flex;gap:6px;align-items:center;">
                            <button type="button" class="btn btn-secondary btn-sm delete-folder-btn" data-sec-idx="${secIdx}" data-f-idx="${fIdx}" style="color:#EF4444;padding:4px 8px;" title="Delete this folder">
                                <i data-lucide="trash-2" style="width:14px;height:14px;"></i>
                            </button>
                        </div>
                    </div>`;
                }).join("")}
            </div>
        ` : `
            <p style="font-size:0.8rem;color:var(--text-muted);margin:0;">No folders created yet. Click "Create Folder" to group tools (e.g. Drilling Tools).</p>
        `}
    </div>`;
}

/* ── Add Custom Value (for Cutting Tool & Material) ──────────────────────── */
function renderAddCustomValueForm(sec, secIdx) {
    if (sec.key !== "tool_family" && sec.key !== "material") return "";

    const placeholderVal = sec.key === "tool_family" ? "e.g. SEMT" : "e.g. CERAMIC";
    const placeholderLbl = sec.key === "tool_family" ? "e.g. Spiral End Mill Tip" : "e.g. High Performance Ceramic";

    const folderSelectHtml = sec.key === "tool_family" && (sec.folders || []).length ? `
        <div style="min-width:160px;">
            <select class="form-input add-custom-folder-select" data-sec-idx="${secIdx}" style="height:32px;font-size:0.82rem;" title="Target Folder (optional)">
                <option value="">Folder: None (Top Level)</option>
                ${sec.folders.map(f => `<option value="${Store.escapeAttr(f.id)}">📁 ${Store.escapeHtml(f.label)}</option>`).join("")}
            </select>
        </div>
    ` : "";

    return `
    <div style="background:var(--bg-subtle,#f8fafc);border:1px dashed var(--border-subtle);border-radius:6px;padding:12px;margin-bottom:16px;">
        <h6 style="margin:0 0 8px;font-size:0.82rem;font-weight:700;color:var(--text-main);display:flex;align-items:center;gap:6px;">
            <i data-lucide="plus-circle" style="width:14px;height:14px;color:var(--primary-blue);"></i> Add New ${Store.escapeHtml(sec.name)} Value
        </h6>
        <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
            <div style="width:140px;">
                <input type="text" class="form-input add-custom-val-input" data-sec-idx="${secIdx}" placeholder="${placeholderVal}" style="height:32px;font-size:0.85rem;text-transform:uppercase;" title="Original Search Value (Code)">
            </div>
            <div style="flex:1;min-width:180px;">
                <input type="text" class="form-input add-custom-lbl-input" data-sec-idx="${secIdx}" placeholder="${placeholderLbl}" style="height:32px;font-size:0.85rem;" title="Customer Display Label">
            </div>
            ${folderSelectHtml}
            <button type="button" class="btn btn-secondary btn-sm add-custom-val-btn" data-sec-idx="${secIdx}" style="padding:6px 14px;font-weight:600;">
                <i data-lucide="plus" style="width:14px;height:14px;"></i> Add
            </button>
        </div>
        <p style="font-size:0.72rem;color:var(--text-muted);margin:6px 0 0;">
            The search value is matched in product models. The display label is what customers see in filters and chips.
        </p>
    </div>`;
}

/* ── Bind Event Listeners ─────────────────────────────────────────────────── */
function bindAdminCatalogFilterEvents() {
    const container = document.getElementById("admin-catalog-filters-list");
    if (!container) return;

    // Expand / Collapse Section Body
    container.querySelectorAll(".sec-expand-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            const secIdx = parseInt(btn.dataset.secIdx, 10);
            const sec = adminCatalogSections[secIdx];
            if (!sec) return;
            if (adminExpandedSections.has(sec.key)) {
                adminExpandedSections.delete(sec.key);
            } else {
                adminExpandedSections.add(sec.key);
            }
            renderAdminCatalogFilters();
        });
    });

    // Reorder Section Up / Down
    container.querySelectorAll(".sec-reorder-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            const secIdx = parseInt(btn.dataset.secIdx, 10);
            const dir = btn.dataset.dir;
            const targetIdx = dir === "up" ? secIdx - 1 : secIdx + 1;
            if (targetIdx < 0 || targetIdx >= adminCatalogSections.length) return;

            const temp = adminCatalogSections[secIdx];
            adminCatalogSections[secIdx] = adminCatalogSections[targetIdx];
            adminCatalogSections[targetIdx] = temp;
            renderAdminCatalogFilters();
        });
    });

    // Enable / Disable Section Toggle
    container.querySelectorAll(".sec-enabled-toggle").forEach(cb => {
        cb.addEventListener("change", () => {
            const secIdx = parseInt(cb.dataset.secIdx, 10);
            if (adminCatalogSections[secIdx]) {
                adminCatalogSections[secIdx].enabled = cb.checked;
                renderAdminCatalogFilters();
            }
        });
    });

    // Custom Section Title Input
    container.querySelectorAll(".sec-title-input").forEach(inp => {
        inp.addEventListener("input", () => {
            const secIdx = parseInt(inp.dataset.secIdx, 10);
            if (adminCatalogSections[secIdx]) {
                adminCatalogSections[secIdx].title = inp.value;
            }
        });
    });

    // Search filter within section values table
    container.querySelectorAll(".sec-val-search-input").forEach(inp => {
        inp.addEventListener("input", () => {
            const key = inp.dataset.secKey;
            adminFilterSearchTerms[key] = inp.value;
            renderAdminCatalogFilters();
            // Restore focus after re-render
            const newInput = container.querySelector(`.sec-val-search-input[data-sec-key="${key}"]`);
            if (newInput) {
                newInput.focus();
                newInput.setSelectionRange(newInput.value.length, newInput.value.length);
            }
        });
    });

    // Enable / Disable Individual Value Toggle
    container.querySelectorAll(".val-enabled-toggle").forEach(cb => {
        cb.addEventListener("change", () => {
            const secIdx = parseInt(cb.dataset.secIdx, 10);
            const valIdx = parseInt(cb.dataset.valIdx, 10);
            if (adminCatalogSections[secIdx] && adminCatalogSections[secIdx].values[valIdx]) {
                adminCatalogSections[secIdx].values[valIdx].enabled = cb.checked;
                // Update badge and row visually without full re-render
                const card = cb.closest(".admin-filter-section-card");
                const enabledCount = adminCatalogSections[secIdx].values.filter(v => v.enabled).length;
                const totalCount = adminCatalogSections[secIdx].values.length;
                const badge = card?.querySelector(".admin-filter-count-badge");
                if (badge) badge.textContent = `${enabledCount}/${totalCount}`;
                const row = cb.closest("tr");
                if (row) {
                    row.style.opacity = cb.checked ? "1" : "0.6";
                    row.style.background = cb.checked ? "" : "var(--bg-subtle,#f8fafc)";
                    const textSpan = cb.parentElement.querySelector("span");
                    if (textSpan) textSpan.textContent = cb.checked ? "On" : "Off";
                }
            }
        });
    });

    // Individual Value Search Value Input
    container.querySelectorAll(".val-search-input").forEach(inp => {
        inp.addEventListener("input", () => {
            const secIdx = parseInt(inp.dataset.secIdx, 10);
            const valIdx = parseInt(inp.dataset.valIdx, 10);
            if (adminCatalogSections[secIdx] && adminCatalogSections[secIdx].values[valIdx]) {
                const valObj = adminCatalogSections[secIdx].values[valIdx];
                let val = inp.value.trim();
                if (adminCatalogSections[secIdx].key === "tool_family" || adminCatalogSections[secIdx].key === "material") {
                    val = val.toUpperCase();
                }
                valObj.search_value = val;

                // Sync label placeholder
                const row = inp.closest("tr");
                const labelInp = row?.querySelector(".val-label-input");
                if (labelInp && !valObj.label) {
                    labelInp.placeholder = val || valObj.value;
                }
            }
        });
    });

    // Reset Search Value to Original Button
    container.querySelectorAll(".val-reset-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            const secIdx = parseInt(btn.dataset.secIdx, 10);
            const valIdx = parseInt(btn.dataset.valIdx, 10);
            if (adminCatalogSections[secIdx] && adminCatalogSections[secIdx].values[valIdx]) {
                const valObj = adminCatalogSections[secIdx].values[valIdx];
                valObj.search_value = valObj.value;
                renderAdminCatalogFilters();
            }
        });
    });

    // Individual Value Display Label Input
    container.querySelectorAll(".val-label-input").forEach(inp => {
        inp.addEventListener("input", () => {
            const secIdx = parseInt(inp.dataset.secIdx, 10);
            const valIdx = parseInt(inp.dataset.valIdx, 10);
            if (adminCatalogSections[secIdx] && adminCatalogSections[secIdx].values[valIdx]) {
                adminCatalogSections[secIdx].values[valIdx].label = inp.value;
            }
        });
    });

    // Delete Custom Value Button
    container.querySelectorAll(".val-delete-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            const secIdx = parseInt(btn.dataset.secIdx, 10);
            const valIdx = parseInt(btn.dataset.valIdx, 10);
            const valObj = adminCatalogSections[secIdx]?.values[valIdx];
            if (!valObj) return;

            if (confirm(`Are you sure you want to delete custom value "${valObj.value}"?`)) {
                adminCatalogSections[secIdx].values.splice(valIdx, 1);
                // Also remove from any folders if present
                if (adminCatalogSections[secIdx].folders) {
                    adminCatalogSections[secIdx].folders.forEach(f => {
                        f.values = (f.values || []).filter(v => v !== valObj.value);
                    });
                }
                renderAdminCatalogFilters();
            }
        });
    });

    // Add Custom Value Button
    container.querySelectorAll(".add-custom-val-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            const secIdx = parseInt(btn.dataset.secIdx, 10);
            const sec = adminCatalogSections[secIdx];
            if (!sec) return;

            const valInput = container.querySelector(`.add-custom-val-input[data-sec-idx="${secIdx}"]`);
            const lblInput = container.querySelector(`.add-custom-lbl-input[data-sec-idx="${secIdx}"]`);
            const folderSelect = container.querySelector(`.add-custom-folder-select[data-sec-idx="${secIdx}"]`);
            const targetFolderId = folderSelect?.value;

            const rawVal = (valInput?.value || "").trim().toUpperCase();
            const rawLbl = (lblInput?.value || "").trim();

            if (!rawVal) {
                Store.toast("Please enter a search value (code).", "error");
                valInput?.focus();
                return;
            }

            if (/[,%_]/.test(rawVal)) {
                Store.toast("Value must not contain commas (,), percent (%), or underscores (_).", "error");
                valInput?.focus();
                return;
            }

            if (sec.values.some(v => v.value.toUpperCase() === rawVal)) {
                Store.toast(`Value "${rawVal}" already exists in ${sec.name}.`, "error");
                valInput?.focus();
                return;
            }

            sec.values.push({
                value: rawVal,
                search_value: rawVal,
                label: rawLbl || rawVal,
                enabled: true,
                custom: true
            });

            if (targetFolderId && sec.folders) {
                const targetFolder = sec.folders.find(f => f.id === targetFolderId);
                if (targetFolder) {
                    if (!targetFolder.values) targetFolder.values = [];
                    targetFolder.values.push(rawVal);
                    Store.toast(`Added custom value "${rawVal}" to folder "${targetFolder.label}".`, "success");
                }
            } else {
                Store.toast(`Added custom value "${rawVal}" to ${sec.name}.`, "success");
            }
            renderAdminCatalogFilters();
        });
    });

    // Folder Actions (Cutting Tools)
    const toggleFolderBtn = document.getElementById("toggle-add-folder-form-btn");
    const folderFormWrap = document.getElementById("add-folder-form-wrap");
    if (toggleFolderBtn && folderFormWrap) {
        toggleFolderBtn.addEventListener("click", () => {
            const isVisible = folderFormWrap.style.display !== "none";
            folderFormWrap.style.display = isVisible ? "none" : "block";
        });
    }

    const cancelFolderBtn = document.getElementById("cancel-create-folder-btn");
    if (cancelFolderBtn && folderFormWrap) {
        cancelFolderBtn.addEventListener("click", () => {
            folderFormWrap.style.display = "none";
        });
    }

    // Submit Create Folder
    const submitFolderBtn = document.getElementById("submit-create-folder-btn");
    if (submitFolderBtn) {
        submitFolderBtn.addEventListener("click", () => {
            const secIdx = parseInt(submitFolderBtn.dataset.secIdx, 10);
            const sec = adminCatalogSections[secIdx];
            if (!sec) return;

            const nameInput = document.getElementById("new-folder-name");
            const folderName = (nameInput?.value || "").trim();

            if (!folderName) {
                Store.toast("Please enter a folder name.", "error");
                nameInput?.focus();
                return;
            }

            const checkedTools = [...document.querySelectorAll(".new-folder-tool-cb:checked")]
                .map(cb => cb.value);

            // Remove selected tools from existing folders so a tool is in only one folder
            if (!sec.folders) sec.folders = [];
            if (checkedTools.length) {
                sec.folders.forEach(f => {
                    f.values = (f.values || []).filter(v => !checkedTools.includes(v));
                });
            }

            sec.folders.push({
                id: "f_" + Math.random().toString(36).substring(2, 10),
                label: folderName,
                enabled: true,
                values: checkedTools
            });

            Store.toast(`Folder "${folderName}" created${checkedTools.length ? ` with ${checkedTools.length} tools.` : '. You can now add tools to it.'}`, "success");
            renderAdminCatalogFilters();
        });
    }

    // Add Tool to Existing Folder from Folder Card inline select
    container.querySelectorAll(".add-tool-to-folder-select").forEach(sel => {
        sel.addEventListener("change", () => {
            const secIdx = parseInt(sel.dataset.secIdx, 10);
            const fIdx = parseInt(sel.dataset.fIdx, 10);
            const toolVal = sel.value;
            if (!toolVal) return;

            const sec = adminCatalogSections[secIdx];
            const folder = sec?.folders?.[fIdx];
            if (!sec || !folder) return;

            // Remove tool from any other folder in this section
            (sec.folders || []).forEach((f, idx) => {
                if (idx !== fIdx) {
                    f.values = (f.values || []).filter(v => v !== toolVal);
                }
            });

            if (!folder.values) folder.values = [];
            if (!folder.values.includes(toolVal)) {
                folder.values.push(toolVal);
            }

            Store.toast(`Added "${toolVal}" to folder "${folder.label}".`, "success");
            renderAdminCatalogFilters();
        });
    });

    // Assign / Reassign Tool Folder from Values Table
    container.querySelectorAll(".tool-folder-assign-select").forEach(sel => {
        sel.addEventListener("change", () => {
            const secIdx = parseInt(sel.dataset.secIdx, 10);
            const toolVal = sel.dataset.toolVal;
            const targetFolderId = sel.value;

            const sec = adminCatalogSections[secIdx];
            if (!sec) return;

            // Remove tool from all folders in this section first
            (sec.folders || []).forEach(f => {
                f.values = (f.values || []).filter(v => v !== toolVal);
            });

            // If a folder was selected, add tool to that folder
            if (targetFolderId) {
                const targetFolder = (sec.folders || []).find(f => f.id === targetFolderId);
                if (targetFolder) {
                    if (!targetFolder.values) targetFolder.values = [];
                    targetFolder.values.push(toolVal);
                    Store.toast(`Assigned "${toolVal}" to folder "${targetFolder.label}".`, "success");
                }
            } else {
                Store.toast(`Moved "${toolVal}" to top level (no folder).`, "info");
            }

            renderAdminCatalogFilters();
        });
    });

    // Folder Enable Toggle
    container.querySelectorAll(".folder-enabled-toggle").forEach(cb => {
        cb.addEventListener("change", () => {
            const secIdx = parseInt(cb.dataset.secIdx, 10);
            const fIdx = parseInt(cb.dataset.fIdx, 10);
            if (adminCatalogSections[secIdx]?.folders?.[fIdx]) {
                adminCatalogSections[secIdx].folders[fIdx].enabled = cb.checked;
            }
        });
    });

    // Folder Label Input
    container.querySelectorAll(".folder-label-input").forEach(inp => {
        inp.addEventListener("input", () => {
            const secIdx = parseInt(inp.dataset.secIdx, 10);
            const fIdx = parseInt(inp.dataset.fIdx, 10);
            if (adminCatalogSections[secIdx]?.folders?.[fIdx]) {
                adminCatalogSections[secIdx].folders[fIdx].label = inp.value;
            }
        });
    });

    // Remove single tool from folder
    container.querySelectorAll(".remove-tool-from-folder-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            const secIdx = parseInt(btn.dataset.secIdx, 10);
            const fIdx = parseInt(btn.dataset.fIdx, 10);
            const toolVal = btn.dataset.toolVal;
            const folder = adminCatalogSections[secIdx]?.folders?.[fIdx];
            if (!folder) return;

            folder.values = (folder.values || []).filter(v => v !== toolVal);
            renderAdminCatalogFilters();
        });
    });

    // Delete Folder
    container.querySelectorAll(".delete-folder-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            const secIdx = parseInt(btn.dataset.secIdx, 10);
            const fIdx = parseInt(btn.dataset.fIdx, 10);
            const folder = adminCatalogSections[secIdx]?.folders?.[fIdx];
            if (!folder) return;

            if (confirm(`Delete folder "${folder.label}"? (Tools inside will return to top-level)`)) {
                adminCatalogSections[secIdx].folders.splice(fIdx, 1);
                renderAdminCatalogFilters();
            }
        });
    });
}

/* ── Save Settings ───────────────────────────────────────────────────────── */
function initAdminCatalogFiltersSave() {
    const saveBtn = document.getElementById("save-catalog-filters-btn");
    if (!saveBtn) return;

    saveBtn.addEventListener("click", () => {
        const statusEl = document.getElementById("save-catalog-filters-status");
        saveBtn.disabled = true;
        if (statusEl) statusEl.textContent = "Saving…";

        Store.call("custom_webshop.api.catalog_filters.save_catalog_filter_config", {
            sections: JSON.stringify(adminCatalogSections)
        }).then(() => {
            Store.toast("Catalog filter settings saved successfully!", "success");
            if (statusEl) statusEl.textContent = "Saved.";
            // Reload to ensure merged state is updated
            window.loadAdminCatalogFilters();
        }).catch(err => {
            Store.toast(err.message || Store.t("error_generic"), "error");
            if (statusEl) statusEl.textContent = "Error saving.";
        }).finally(() => {
            saveBtn.disabled = false;
            setTimeout(() => { if (statusEl) statusEl.textContent = ""; }, 3500);
        });
    });
}

document.addEventListener("DOMContentLoaded", () => {
    initAdminCatalogFiltersSave();
});
