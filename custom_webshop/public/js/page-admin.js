/* ==========================================================================
   CNCLeaders — Admin Page Controller
   Standalone admin page (/admin). Auth guard is enforced server-side.
   Depends on: store.js
   Uses: custom_webshop.api.slides.*, custom_webshop.api.catalog.*
   ========================================================================== */

/* ── Tab navigation ──────────────────────────────────────────────────────── */
function initAdminTabs() {
    document.querySelectorAll(".admin-menu-link").forEach(link => {
        link.addEventListener("click", e => {
            e.preventDefault();
            const tab = link.dataset.tab;

            document.querySelectorAll(".admin-menu-link").forEach(l => l.classList.remove("active"));
            link.classList.add("active");

            document.querySelectorAll(".admin-tab-content").forEach(p => p.classList.remove("active"));
            const panel = document.getElementById(`admin-tab-${tab}`);
            if (panel) panel.classList.add("active");

            if (tab === "slideshow")    loadAdminSlides();
            if (tab === "toolfamilies") loadAdminToolFamilies();
            if (tab === "brands")       loadAdminBrands();
            if (tab === "productspecs") loadAdminProductSpecs();
            if (tab === "catalogfilters" && window.loadAdminCatalogFilters) window.loadAdminCatalogFilters();
            if (tab === "services" && window.loadAdminServices) window.loadAdminServices();
        });
    });
}

/* ══════════════════════════════════════════════════════════════════════════
   SLIDE CUSTOMIZER
   ══════════════════════════════════════════════════════════════════════════ */

let adminSlides = [];

function formatAdminSlideButtonsCell(slide) {
    if (Array.isArray(slide.buttons)) {
        if (!slide.buttons.length) {
            return `<span style="color:var(--text-muted);font-size:0.8rem;">No buttons</span>`;
        }
        return slide.buttons.map(b => {
            const label = Store.escapeHtml(b.label || "");
            const url = Store.escapeHtml(b.url || "/catalog");
            const badgeStyle = b.style === "secondary"
                ? "border:1px solid var(--border-subtle);color:var(--text-main);"
                : "background:var(--primary-blue,#2563eb);color:#fff;";
            return `<div style="margin-bottom:4px;font-size:0.8rem;"><span style="display:inline-block;padding:2px 8px;border-radius:4px;font-weight:600;${badgeStyle}">${label}</span> <a href="${url}" style="color:var(--primary-blue);margin-inline-start:4px;">${url}</a></div>`;
        }).join("");
    }
    const link = Store.escapeHtml(slide.link || "/catalog");
    return `<a href="${link}" style="color:var(--primary-blue);font-size:0.85rem;">${link}</a>`;
}

function renderAdminSlideshowTable(slides) {
    const tbody = document.getElementById("admin-slides-rows");
    if (!tbody) return;

    if (!slides || !slides.length) {
        tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--text-muted);padding:24px;">No slides in registry yet (fallback slides will display until you add one).</td></tr>`;
        return;
    }

    tbody.innerHTML = slides.map((slide, idx) => {
        const img = Store.escapeHtml(slide.image || "/assets/custom_webshop/images/placeholder.svg");
        const title = Store.escapeHtml(slide.title || "—");
        const eyebrow = Store.escapeHtml(slide.eyebrow || "");
        const name = Store.escapeHtml(slide.name || "");
        return `
        <tr>
            <td style="font-weight:700;color:var(--primary-blue);">${idx + 1}</td>
            <td>
                <div style="width:80px;height:50px;overflow:hidden;border-radius:4px;background:#111;">
                    <img src="${img}" style="width:100%;height:100%;object-fit:cover;" alt="slide" onerror="this.onerror=null;this.src='/assets/custom_webshop/images/placeholder.svg';">
                </div>
            </td>
            <td>
                <div style="font-weight:600;font-size:0.9rem;">${title}</div>
                <div style="font-size:0.75rem;color:var(--text-muted);margin-top:4px;">${eyebrow}</div>
            </td>
            <td>${formatAdminSlideButtonsCell(slide)}</td>
            <td>
                <div style="display:flex;gap:8px;">
                    <button class="btn btn-secondary btn-sm" onclick="editSlide('${name}')" title="Edit">
                        <i data-lucide="pencil" style="width:14px;height:14px;"></i>
                    </button>
                    <button class="btn btn-secondary btn-sm" onclick="moveSlide('${name}','up')" title="Move Up">
                        <i data-lucide="arrow-up" style="width:14px;height:14px;"></i>
                    </button>
                    <button class="btn btn-secondary btn-sm" onclick="moveSlide('${name}','down')" title="Move Down">
                        <i data-lucide="arrow-down" style="width:14px;height:14px;"></i>
                    </button>
                    <button class="btn btn-secondary btn-sm" style="color:#EF4444;" onclick="deleteSlide('${name}')" title="Delete">
                        <i data-lucide="trash-2" style="width:14px;height:14px;"></i>
                    </button>
                </div>
            </td>
        </tr>`;
    }).join("");

    if (window.lucide) lucide.createIcons({ nodes: [tbody] });
}

function loadAdminSlides() {
    Store.call("custom_webshop.api.slides.get_slides")
        .then(data => {
            adminSlides = Array.isArray(data) ? data : [];
            renderAdminSlideshowTable(adminSlides);
        })
        .catch(() => renderAdminSlideshowTable([]));
}

window.deleteSlide = function(slideName) {
    if (!confirm("Delete this slide from the hero carousel?")) return;
    Store.call("custom_webshop.api.slides.delete_slide", { slide_name: slideName })
        .then(() => { Store.toast("Slide deleted.", "info"); loadAdminSlides(); })
        .catch(err => Store.toast(err.message || Store.t("error_generic"), "error"));
};

window.moveSlide = function(slideName, direction) {
    const idx = adminSlides.findIndex(s => s.name === slideName);
    if (idx < 0) return;
    const newIdx = direction === "up" ? idx - 1 : idx + 1;
    if (newIdx < 0 || newIdx >= adminSlides.length) return;
    [adminSlides[idx], adminSlides[newIdx]] = [adminSlides[newIdx], adminSlides[idx]];
    Store.call("custom_webshop.api.slides.reorder_slides", {
        slide_names: JSON.stringify(adminSlides.map(s => s.name))
    }).then(() => renderAdminSlideshowTable(adminSlides))
      .catch(err => { Store.toast(err.message || Store.t("error_generic"), "error"); loadAdminSlides(); });
};

/* ── Slide CTA Buttons Builder & Live Preview ───────────────────────────── */
let updateSlidePreviewFn = null;

function getSlideButtonsFromForm() {
    const list = document.getElementById("slide-buttons-list");
    if (!list) return [];
    const buttons = [];
    list.querySelectorAll(".slide-btn-row").forEach(row => {
        const label = row.querySelector(".slide-btn-label")?.value?.trim() || "";
        const url = row.querySelector(".slide-btn-url")?.value?.trim() || "/catalog";
        const style = row.querySelector(".slide-btn-style")?.value === "secondary" ? "secondary" : "primary";
        if (label) {
            buttons.push({ label, url, style });
        }
    });
    return buttons;
}

function addSlideButtonRow({ label = "", url = "/catalog", style = "primary" } = {}) {
    const list = document.getElementById("slide-buttons-list");
    if (!list) return;

    const row = document.createElement("div");
    row.className = "slide-btn-row";
    row.style.cssText = "display:grid; grid-template-columns:1.2fr 1.2fr 110px auto; gap:6px; align-items:center;";
    row.innerHTML = `
        <input type="text" class="form-input slide-btn-label" placeholder="Button text (e.g. تصفح المنتجات)" value="${Store.escapeHtml(label)}" style="font-size:0.82rem; padding:6px 8px;">
        <input type="text" class="form-input slide-btn-url" placeholder="/catalog" value="${Store.escapeHtml(url)}" style="font-size:0.82rem; padding:6px 8px;">
        <select class="form-input slide-btn-style" style="font-size:0.82rem; padding:6px 6px;">
            <option value="primary" ${style === "primary" ? "selected" : ""}>Primary</option>
            <option value="secondary" ${style === "secondary" ? "selected" : ""}>Secondary</option>
        </select>
        <button type="button" class="btn btn-secondary btn-sm remove-slide-btn-row" title="Remove button" style="color:#EF4444; padding:6px 8px;">
            <i data-lucide="x" style="width:14px;height:14px;pointer-events:none;"></i>
        </button>
    `;

    row.querySelector(".slide-btn-label")?.addEventListener("input", () => updateSlidePreviewFn && updateSlidePreviewFn());
    row.querySelector(".slide-btn-url")?.addEventListener("input", () => updateSlidePreviewFn && updateSlidePreviewFn());
    row.querySelector(".slide-btn-style")?.addEventListener("change", () => updateSlidePreviewFn && updateSlidePreviewFn());
    row.querySelector(".remove-slide-btn-row")?.addEventListener("click", () => {
        row.remove();
        if (updateSlidePreviewFn) updateSlidePreviewFn();
    });

    list.appendChild(row);
    if (window.lucide) lucide.createIcons({ nodes: [row] });
    if (updateSlidePreviewFn) updateSlidePreviewFn();
}

function setSlideButtonRows(buttons) {
    const list = document.getElementById("slide-buttons-list");
    if (!list) return;
    list.innerHTML = "";
    if (Array.isArray(buttons)) {
        buttons.forEach(b => addSlideButtonRow(b));
    } else {
        addSlideButtonRow({ label: "", url: "/catalog", style: "primary" });
    }
    if (updateSlidePreviewFn) updateSlidePreviewFn();
}

function resolvePreviewBgPosition(pos) {
    if (pos === "auto") {
        return document.body.classList.contains("rtl") ? "left center" : "right center";
    }
    if (pos === "top") return "center top";
    if (pos === "bottom") return "center bottom";
    if (pos === "left") return "left center";
    if (pos === "right") return "right center";
    return "center center";
}

function initSlidePreview() {
    const fields = {
        eyebrow: document.getElementById("slide-eyebrow"),
        title:   document.getElementById("slide-title"),
        subtitle:document.getElementById("slide-subtitle"),
        image:   document.getElementById("slide-image-url"),
        fit:     document.getElementById("slide-image-fit"),
        pos:     document.getElementById("slide-image-position"),
    };
    const preview = {
        panel:   document.getElementById("slide-preview-panel"),
        bg:      document.getElementById("slide-preview-bg"),
        grad:    document.getElementById("slide-preview-gradient"),
        content: document.getElementById("slide-preview-content"),
        media:   document.getElementById("slide-preview-media"),
        imgEl:   document.getElementById("slide-preview-img"),
        eyebrow: document.getElementById("slide-preview-eyebrow"),
        title:   document.getElementById("slide-preview-title"),
        subtitle:document.getElementById("slide-preview-subtitle"),
        buttons: document.getElementById("slide-preview-buttons"),
    };
    if (!preview.bg) return;

    function update() {
        const img = fields.image?.value?.trim() || "";
        const fit = fields.fit?.value === "cover" ? "cover" : "contain";
        const pos = fields.pos?.value || "auto";
        const isRtl = document.body.classList.contains("rtl");

        if (fit === "contain") {
            preview.bg.style.display = "none";
            if (preview.panel) {
                preview.panel.style.display = "grid";
                preview.panel.style.gridTemplateColumns = "1.05fr 0.95fr";
                preview.panel.style.alignItems = "center";
                preview.panel.style.gap = "14px";
                preview.panel.style.padding = "18px 22px";
            }
            if (preview.grad) {
                preview.grad.style.background = isRtl
                    ? "linear-gradient(270deg,rgba(11,19,41,0.82) 0%,rgba(11,19,41,0.35) 55%,rgba(11,19,41,0.05) 100%)"
                    : "linear-gradient(90deg,rgba(11,19,41,0.82) 0%,rgba(11,19,41,0.35) 55%,rgba(11,19,41,0.05) 100%)";
            }
            if (preview.content && preview.media) {
                let contentCol = 1;
                let mediaCol = 2;
                let justify = "flex-end";
                let align = "center";
                let maxH = "100%";

                if (pos === "left") {
                    contentCol = isRtl ? 1 : 2;
                    mediaCol = isRtl ? 2 : 1;
                    justify = isRtl ? "flex-end" : "flex-start";
                } else if (pos === "right") {
                    contentCol = isRtl ? 2 : 1;
                    mediaCol = isRtl ? 1 : 2;
                    justify = isRtl ? "flex-start" : "flex-end";
                } else if (pos === "center") {
                    justify = "center";
                } else if (pos === "top") {
                    justify = "center";
                    align = "flex-start";
                    maxH = "82%";
                } else if (pos === "bottom") {
                    justify = "center";
                    align = "flex-end";
                    maxH = "82%";
                }

                preview.content.style.gridColumn = String(contentCol);
                preview.content.style.gridRow = "1";
                preview.media.style.display = "flex";
                preview.media.style.gridColumn = String(mediaCol);
                preview.media.style.gridRow = "1";

                const blurEl = document.getElementById("slide-preview-media-blur");
                if (blurEl) {
                    blurEl.style.backgroundImage = img ? `url('${img}')` : "";
                }

                if (preview.imgEl) {
                    preview.imgEl.style.objectPosition =
                        pos === "top" ? "center top"
                            : pos === "bottom" ? "center bottom"
                                : "center center";
                    if (img) {
                        preview.imgEl.src = img;
                        preview.imgEl.style.display = "block";
                    } else {
                        preview.imgEl.removeAttribute("src");
                        preview.imgEl.style.display = "none";
                    }
                }
            }
        } else {
            if (preview.media) preview.media.style.display = "none";
            if (preview.panel) {
                preview.panel.style.display = "block";
                preview.panel.style.padding = "22px";
            }
            if (preview.content) {
                preview.content.style.height = "100%";
                preview.content.style.maxWidth = "72%";
            }
            if (preview.grad) {
                preview.grad.style.background = isRtl
                    ? "linear-gradient(270deg,rgba(11,19,41,0.9) 0%,rgba(11,19,41,0.6) 48%,rgba(11,19,41,0.12) 100%)"
                    : "linear-gradient(90deg,rgba(11,19,41,0.9) 0%,rgba(11,19,41,0.6) 48%,rgba(11,19,41,0.12) 100%)";
            }
            preview.bg.style.display = "block";
            preview.bg.style.backgroundImage = img ? `url('${img}')` : "";
            preview.bg.style.backgroundSize = "cover";
            preview.bg.style.backgroundPosition = resolvePreviewBgPosition(pos);
            preview.bg.style.backgroundRepeat = "no-repeat";
        }

        if (fit === "contain" && preview.content) {
            preview.content.style.height = "auto";
            preview.content.style.maxWidth = "100%";
        }

        preview.eyebrow.textContent  = fields.eyebrow?.value  || "EYEBROW CAPTION";
        preview.title.textContent    = fields.title?.value    || "Hero Title Text";
        preview.subtitle.textContent = fields.subtitle?.value || "Subtitle description goes here.";

        if (preview.buttons) {
            const buttons = getSlideButtonsFromForm();
            preview.buttons.innerHTML = buttons.map(b => {
                const styleCss = b.style === "secondary"
                    ? "background:rgba(255,255,255,0.12);border:1px solid rgba(255,255,255,0.45);color:#fff;"
                    : "background:var(--primary-blue,#2563eb);color:#fff;";
                return `<span style="display:inline-block;padding:6px 14px;${styleCss}border-radius:4px;font-size:0.75rem;font-weight:600;">${Store.escapeHtml(b.label)}</span>`;
            }).join("");
        }
    }

    updateSlidePreviewFn = update;
    Object.values(fields).forEach(el => {
        if (!el) return;
        el.addEventListener("input", update);
        el.addEventListener("change", update);
    });
    update();
}

function resetSlideForm() {
    const form = document.getElementById("admin-add-slide-form");
    if (form) form.reset();
    const editingEl = document.getElementById("slide-editing-name");
    const headingEl = document.getElementById("slide-form-heading");
    const submitBtn = document.getElementById("slide-submit-btn");
    const cancelBtn = document.getElementById("cancel-slide-edit-btn");
    const fitEl = document.getElementById("slide-image-fit");
    const posEl = document.getElementById("slide-image-position");

    if (editingEl) editingEl.value = "";
    if (fitEl) fitEl.value = "contain";
    if (posEl) posEl.value = "auto";
    if (headingEl) headingEl.textContent = "Add Custom Banner Slide";
    if (submitBtn) {
        submitBtn.innerHTML = '<i data-lucide="plus-circle" class="btn-icon"></i> Add Slide to Hero';
        if (window.lucide) lucide.createIcons({ nodes: [submitBtn] });
    }
    if (cancelBtn) cancelBtn.style.display = "none";
    if (typeof setSlideImage === "function") setSlideImage("", "");
    setSlideButtonRows([{ label: "", url: "/catalog", style: "primary" }]);
    if (updateSlidePreviewFn) updateSlidePreviewFn();
}

window.editSlide = function(slideName) {
    const slide = adminSlides.find(s => s.name === slideName);
    if (!slide) return;

    const editingEl = document.getElementById("slide-editing-name");
    const headingEl = document.getElementById("slide-form-heading");
    const submitBtn = document.getElementById("slide-submit-btn");
    const cancelBtn = document.getElementById("cancel-slide-edit-btn");

    if (editingEl) editingEl.value = slide.name;
    if (headingEl) headingEl.textContent = "Edit Banner Slide";
    if (submitBtn) {
        submitBtn.innerHTML = '<i data-lucide="save" class="btn-icon"></i> Save Slide Changes';
        if (window.lucide) lucide.createIcons({ nodes: [submitBtn] });
    }
    if (cancelBtn) cancelBtn.style.display = "";

    const eyebrowEl = document.getElementById("slide-eyebrow");
    const titleEl = document.getElementById("slide-title");
    const subtitleEl = document.getElementById("slide-subtitle");
    const fitEl = document.getElementById("slide-image-fit");
    const posEl = document.getElementById("slide-image-position");
    if (eyebrowEl) eyebrowEl.value = slide.eyebrow || "";
    if (titleEl) titleEl.value = slide.title || "";
    if (subtitleEl) subtitleEl.value = slide.subtitle || "";
    if (fitEl) fitEl.value = slide.image_fit || "contain";
    if (posEl) posEl.value = slide.image_position || "auto";
    if (typeof setSlideImage === "function") setSlideImage(slide.image || "", "");

    if (Array.isArray(slide.buttons)) {
        setSlideButtonRows(slide.buttons);
    } else {
        setSlideButtonRows([{ label: "", url: slide.link || "/catalog", style: "primary" }]);
    }

    if (updateSlidePreviewFn) updateSlidePreviewFn();
    document.getElementById("admin-add-slide-form")?.scrollIntoView({ behavior: "smooth", block: "start" });
};

/* ── Add / Edit slide form ───────────────────────────────────────────────── */
function initAdminSlideForm() {
    const form = document.getElementById("admin-add-slide-form");
    if (!form) return;

    const addBtn = document.getElementById("add-slide-btn-row");
    if (addBtn) {
        addBtn.addEventListener("click", () => addSlideButtonRow({ label: "", url: "/catalog", style: "secondary" }));
    }

    const cancelBtn = document.getElementById("cancel-slide-edit-btn");
    if (cancelBtn) {
        cancelBtn.addEventListener("click", resetSlideForm);
    }

    const restoreBtn = document.getElementById("restore-default-slides-btn");
    if (restoreBtn) {
        restoreBtn.addEventListener("click", () => {
            restoreBtn.disabled = true;
            Store.call("custom_webshop.api.slides.restore_default_slides")
                .then(res => {
                    Store.toast(res?.message || "Default slides restored.", "success");
                    loadAdminSlides();
                })
                .catch(err => Store.toast(err.message || Store.t("error_generic"), "error"))
                .finally(() => {
                    restoreBtn.disabled = false;
                });
        });
    }

    setSlideButtonRows([{ label: "", url: "/catalog", style: "primary" }]);

    form.addEventListener("submit", e => {
        e.preventDefault();
        const eyebrow   = document.getElementById("slide-eyebrow")?.value?.trim();
        const title     = document.getElementById("slide-title")?.value?.trim();
        const subtitle  = document.getElementById("slide-subtitle")?.value?.trim();
        const image     = document.getElementById("slide-image-url")?.value?.trim() || "";
        const imageFit  = document.getElementById("slide-image-fit")?.value || "contain";
        const imagePos  = document.getElementById("slide-image-position")?.value || "auto";
        const slideName = document.getElementById("slide-editing-name")?.value?.trim() || null;
        const buttons   = getSlideButtonsFromForm();
        const link      = buttons.length ? buttons[0].url : "/catalog";

        if (!eyebrow || !title || !subtitle) {
            Store.toast("Please fill in all required fields.", "error");
            return;
        }

        const btn = document.getElementById("slide-submit-btn") || form.querySelector('[type="submit"]');
        if (btn) { btn.disabled = true; btn.textContent = Store.t("loading"); }

        Store.call("custom_webshop.api.slides.save_slide", {
            eyebrow,
            title,
            subtitle,
            link,
            image,
            slide_name: slideName,
            buttons: JSON.stringify(buttons),
            image_fit: imageFit,
            image_position: imagePos,
        }).then(() => {
            Store.toast(slideName ? "Slide updated successfully!" : "Slide added successfully!", "success");
            resetSlideForm();
            loadAdminSlides();
        }).catch(err => Store.toast(err.message || Store.t("error_generic"), "error"))
          .finally(() => {
              if (btn) {
                  btn.disabled = false;
                  const isEditing = !!document.getElementById("slide-editing-name")?.value?.trim();
                  btn.innerHTML = isEditing
                      ? '<i data-lucide="save" class="btn-icon"></i> Save Slide Changes'
                      : '<i data-lucide="plus-circle" class="btn-icon"></i> Add Slide to Hero';
                  if (window.lucide) lucide.createIcons({ nodes: [btn] });
              }
          });
    });
}

/* ══════════════════════════════════════════════════════════════════════════
   SLIDE IMAGE PICKER (MEDIA LIBRARY & UPLOAD)
   ══════════════════════════════════════════════════════════════════════════ */

let cachedImageFiles = [];
let modalSelectedImage = null; // { file_url, file_name }
let activeImagePickerCallback = null;

function applyPickedImage(fileUrl, fileName) {
    if (typeof activeImagePickerCallback === "function") {
        activeImagePickerCallback(fileUrl, fileName);
    } else {
        setSlideImage(fileUrl, fileName);
    }
}

function setSlideImage(fileUrl, fileName) {
    const hiddenInput = document.getElementById("slide-image-url");
    const thumbImg = document.getElementById("slide-selected-thumb");
    const placeholderIcon = document.getElementById("slide-selected-placeholder-icon");
    const nameEl = document.getElementById("slide-selected-name");
    const pathEl = document.getElementById("slide-selected-path");
    const clearBtn = document.getElementById("clear-selected-image-btn");

    if (fileUrl) {
        if (hiddenInput) {
            hiddenInput.value = fileUrl;
            hiddenInput.dispatchEvent(new Event("input"));
        }
        if (thumbImg) {
            thumbImg.src = fileUrl;
            thumbImg.style.display = "block";
        }
        if (placeholderIcon) placeholderIcon.style.display = "none";
        if (nameEl) nameEl.textContent = fileName || fileUrl.split("/").pop();
        if (pathEl) pathEl.textContent = fileUrl;
        if (clearBtn) clearBtn.style.display = "inline-flex";
    } else {
        if (hiddenInput) {
            hiddenInput.value = "";
            hiddenInput.dispatchEvent(new Event("input"));
        }
        if (thumbImg) {
            thumbImg.src = "";
            thumbImg.style.display = "none";
        }
        if (placeholderIcon) placeholderIcon.style.display = "block";
        if (nameEl) nameEl.textContent = "No image selected";
        if (pathEl) pathEl.textContent = "Choose from media library or upload";
        if (clearBtn) clearBtn.style.display = "none";
    }
}

function openImagePickerModal(onPick = null) {
    const modal = document.getElementById("image-picker-modal");
    if (!modal) return;
    activeImagePickerCallback = typeof onPick === "function" ? onPick : setSlideImage;
    modal.style.display = "flex";
    modalSelectedImage = null;
    updateModalSelectionUI();
    loadLibraryImages();
    if (window.lucide) lucide.createIcons({ nodes: [modal] });
}

window.openAdminImagePicker = openImagePickerModal;

function closeImagePickerModal() {
    const modal = document.getElementById("image-picker-modal");
    if (modal) modal.style.display = "none";
}

function updateModalSelectionUI() {
    const statusEl = document.getElementById("img-modal-selected-status");
    const selectBtn = document.getElementById("img-modal-select-btn");
    if (!statusEl || !selectBtn) return;

    if (modalSelectedImage) {
        statusEl.innerHTML = `Selected: <strong>${modalSelectedImage.file_name}</strong>`;
        selectBtn.disabled = false;
    } else {
        statusEl.textContent = "No image selected";
        selectBtn.disabled = true;
    }

    // Update highlight on grid items
    document.querySelectorAll(".img-grid-item").forEach(card => {
        const check = card.querySelector(".img-grid-check");
        if (modalSelectedImage && card.dataset.url === modalSelectedImage.file_url) {
            card.style.borderColor = "var(--primary-blue, #2563eb)";
            card.style.boxShadow = "0 0 0 2px var(--primary-blue, #2563eb)";
            if (check) check.style.display = "flex";
        } else {
            card.style.borderColor = "var(--border-subtle)";
            card.style.boxShadow = "none";
            if (check) check.style.display = "none";
        }
    });
}

function renderImageGrid(images) {
    const grid = document.getElementById("img-modal-grid");
    if (!grid) return;

    if (!images || !images.length) {
        grid.innerHTML = `<div style="grid-column:1/-1; text-align:center; padding:40px 20px; color:var(--text-muted);">
            <i data-lucide="image-off" style="width:36px; height:36px; margin-bottom:8px; opacity:0.6;"></i>
            <p style="margin:0; font-size:0.9rem;">No image files found in media library.</p>
        </div>`;
        if (window.lucide) lucide.createIcons({ nodes: [grid] });
        return;
    }

    grid.innerHTML = images.map(img => {
        const isSelected = modalSelectedImage && modalSelectedImage.file_url === img.file_url;
        return `
        <div class="img-grid-item" data-url="${img.file_url}" data-name="${img.file_name}"
            style="position:relative; cursor:pointer; border-radius:8px; overflow:hidden; border:2px solid ${isSelected ? "var(--primary-blue, #2563eb)" : "var(--border-subtle)"}; background:var(--bg-subtle, #1e293b); transition:all 0.15s ease; ${isSelected ? "box-shadow:0 0 0 2px var(--primary-blue, #2563eb);" : ""}">
            <div style="aspect-ratio:4/3; width:100%; overflow:hidden; background:#111; display:flex; align-items:center; justify-content:center;">
                <img src="${img.file_url}" alt="${img.file_name}" style="width:100%; height:100%; object-fit:cover;" loading="lazy">
            </div>
            <div style="padding:6px 8px; font-size:0.75rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; background:rgba(0,0,0,0.5); color:#fff;" title="${img.file_name}">
                ${img.file_name}
            </div>
            <div class="img-grid-check" style="position:absolute; top:6px; right:6px; width:22px; height:22px; border-radius:50%; background:var(--primary-blue, #2563eb); color:#fff; display:${isSelected ? "flex" : "none"}; align-items:center; justify-content:center; box-shadow:0 2px 4px rgba(0,0,0,0.3);">
                <i data-lucide="check" style="width:14px; height:14px;"></i>
            </div>
        </div>`;
    }).join("");

    if (window.lucide) lucide.createIcons({ nodes: [grid] });

    grid.querySelectorAll(".img-grid-item").forEach(card => {
        card.addEventListener("click", () => {
            modalSelectedImage = {
                file_url: card.dataset.url,
                file_name: card.dataset.name,
            };
            updateModalSelectionUI();
        });

        card.addEventListener("dblclick", () => {
            modalSelectedImage = {
                file_url: card.dataset.url,
                file_name: card.dataset.name,
            };
            applyPickedImage(modalSelectedImage.file_url, modalSelectedImage.file_name);
            closeImagePickerModal();
        });
    });
}

function loadLibraryImages(search = "") {
    const grid = document.getElementById("img-modal-grid");
    if (grid && !cachedImageFiles.length) {
        grid.innerHTML = `<div style="grid-column:1/-1; text-align:center; padding:30px; color:var(--text-muted); font-size:0.9rem;">Loading images…</div>`;
    }

    Store.call("custom_webshop.api.slides.get_image_files", { search: (search || "").trim() })
        .then(files => {
            cachedImageFiles = Array.isArray(files) ? files : [];
            renderImageGrid(cachedImageFiles);
        })
        .catch(err => {
            if (grid) {
                grid.innerHTML = `<div style="grid-column:1/-1; text-align:center; padding:30px; color:#EF4444; font-size:0.9rem;">Failed to load images: ${err.message || "Error"}</div>`;
            }
        });
}

function initSlideImagePicker() {
    const openBtn = document.getElementById("open-image-picker-btn");
    const clearBtn = document.getElementById("clear-selected-image-btn");
    const closeBtn = document.getElementById("close-image-modal-btn");
    const cancelBtn = document.getElementById("img-modal-cancel-btn");
    const selectBtn = document.getElementById("img-modal-select-btn");
    const refreshBtn = document.getElementById("img-modal-refresh-btn");
    const searchInput = document.getElementById("img-modal-search");
    const modal = document.getElementById("image-picker-modal");

    if (openBtn) openBtn.addEventListener("click", () => openImagePickerModal(setSlideImage));
    if (closeBtn) closeBtn.addEventListener("click", closeImagePickerModal);
    if (cancelBtn) cancelBtn.addEventListener("click", closeImagePickerModal);

    // Backdrop click closes
    if (modal) {
        modal.addEventListener("click", (e) => {
            if (e.target === modal) closeImagePickerModal();
        });
    }

    if (clearBtn) {
        clearBtn.addEventListener("click", () => {
            setSlideImage("", "");
        });
    }

    if (selectBtn) {
        selectBtn.addEventListener("click", () => {
            if (modalSelectedImage) {
                applyPickedImage(modalSelectedImage.file_url, modalSelectedImage.file_name);
                closeImagePickerModal();
            }
        });
    }

    // Modal tabs (Library vs Upload)
    document.querySelectorAll(".img-modal-tab-btn").forEach(tabBtn => {
        tabBtn.addEventListener("click", () => {
            const target = tabBtn.dataset.imgTab;
            document.querySelectorAll(".img-modal-tab-btn").forEach(b => {
                b.classList.remove("active");
                b.style.borderBottomColor = "transparent";
                b.style.color = "var(--text-muted)";
            });
            tabBtn.classList.add("active");
            tabBtn.style.borderBottomColor = "var(--primary-blue, #2563eb)";
            tabBtn.style.color = "var(--primary-blue, #2563eb)";

            const libPanel = document.getElementById("img-tab-library-panel");
            const upPanel = document.getElementById("img-tab-upload-panel");
            if (target === "library") {
                if (libPanel) libPanel.style.display = "block";
                if (upPanel) upPanel.style.display = "none";
            } else {
                if (libPanel) libPanel.style.display = "none";
                if (upPanel) upPanel.style.display = "block";
            }
        });
    });

    // Search filter with debounce
    let searchTimeout = null;
    if (searchInput) {
        searchInput.addEventListener("input", () => {
            clearTimeout(searchTimeout);
            searchTimeout = setTimeout(() => {
                loadLibraryImages(searchInput.value);
            }, 300);
        });
    }

    if (refreshBtn) {
        refreshBtn.addEventListener("click", () => {
            loadLibraryImages(searchInput ? searchInput.value : "");
        });
    }

    // Upload zone handling
    const dropzone = document.getElementById("img-modal-dropzone");
    const fileInput = document.getElementById("img-modal-file-input");
    const uploadStatus = document.getElementById("img-modal-upload-status");

    if (dropzone && fileInput) {
        dropzone.addEventListener("click", () => fileInput.click());

        dropzone.addEventListener("dragover", (e) => {
            e.preventDefault();
            dropzone.style.borderColor = "var(--primary-blue, #2563eb)";
            dropzone.style.background = "rgba(37,99,235,0.06)";
        });

        ["dragleave", "drop"].forEach(evName => {
            dropzone.addEventListener(evName, () => {
                dropzone.style.borderColor = "var(--border-subtle)";
                dropzone.style.background = "var(--bg-subtle, rgba(255,255,255,0.01))";
            });
        });

        dropzone.addEventListener("drop", (e) => {
            e.preventDefault();
            const file = e.dataTransfer.files && e.dataTransfer.files[0];
            if (file) handleSlideFileUpload(file);
        });

        fileInput.addEventListener("change", (e) => {
            const file = e.target.files && e.target.files[0];
            if (file) handleSlideFileUpload(file);
        });
    }

    function handleSlideFileUpload(file) {
        const validTypes = ["image/jpeg", "image/png", "image/webp", "image/svg+xml", "image/gif"];
        if (!validTypes.includes(file.type) && !file.name.match(/\.(jpe?g|png|webp|svg|gif)$/i)) {
            Store.toast("Please select a valid image file (JPG, PNG, WEBP, SVG, GIF).", "error");
            return;
        }

        if (file.size > 10 * 1024 * 1024) {
            Store.toast("File size exceeds 10MB limit.", "error");
            return;
        }

        if (uploadStatus) {
            uploadStatus.style.display = "block";
            uploadStatus.innerHTML = `<span style="color:var(--primary-blue,#2563eb);">Uploading ${file.name}…</span>`;
        }

        const reader = new FileReader();
        reader.onload = (e) => {
            const base64 = e.target.result;
            Store.call("custom_webshop.api.slides.upload_slide_image", {
                filename: file.name,
                file_content: base64,
            }).then(res => {
                if (uploadStatus) uploadStatus.style.display = "none";
                Store.toast("Image uploaded successfully!", "success");
                applyPickedImage(res.file_url, res.file_name);
                closeImagePickerModal();
                if (fileInput) fileInput.value = "";
                cachedImageFiles = [res, ...cachedImageFiles];
            }).catch(err => {
                if (uploadStatus) {
                    uploadStatus.innerHTML = `<span style="color:#EF4444;">Upload failed: ${err.message || "Error"}</span>`;
                }
                Store.toast(err.message || "Failed to upload image.", "error");
            });
        };
        reader.onerror = () => {
            if (uploadStatus) uploadStatus.style.display = "none";
            Store.toast("Failed to read image file.", "error");
        };
        reader.readAsDataURL(file);
    }
}

/* ══════════════════════════════════════════════════════════════════════════
   TOOL FAMILY DISPLAY MANAGER
   ══════════════════════════════════════════════════════════════════════════ */

let adminToolFamilyList = [];

function renderAdminToolFamilyList() {
    const container = document.getElementById("admin-tool-families-list");
    if (!container) return;

    if (!adminToolFamilyList.length) {
        container.innerHTML = `<p style="color:var(--text-muted);">No tool families found in your product catalog.</p>`;
        return;
    }

    container.innerHTML = adminToolFamilyList.map((row, idx) => `
        <div class="admin-attr-row" data-idx="${idx}" style="display:flex;flex-direction:column;gap:8px;padding:12px 14px;border:1px solid var(--border-subtle);border-radius:8px;margin-bottom:10px;background:var(--bg-card,#fff);">
            <div style="display:flex;align-items:center;gap:12px;">
                <label style="display:flex;align-items:center;gap:8px;cursor:pointer;flex:1;min-width:0;">
                    <input type="checkbox" class="tf-enabled-cb" data-idx="${idx}" ${row.enabled ? "checked" : ""} style="width:16px;height:16px;accent-color:var(--primary-blue);">
                    <span style="font-weight:600;font-size:0.95rem;">${Store.escapeHtml(row.tool_family)}</span>
                </label>
                <div style="display:flex;gap:6px;flex-shrink:0;">
                    <button class="btn btn-secondary btn-sm tf-move-btn" data-idx="${idx}" data-dir="up" title="Move Up" ${idx === 0 ? "disabled" : ""}>
                        <i data-lucide="arrow-up" style="width:14px;height:14px;pointer-events:none;"></i>
                    </button>
                    <button class="btn btn-secondary btn-sm tf-move-btn" data-idx="${idx}" data-dir="down" title="Move Down" ${idx === adminToolFamilyList.length - 1 ? "disabled" : ""}>
                        <i data-lucide="arrow-down" style="width:14px;height:14px;pointer-events:none;"></i>
                    </button>
                </div>
            </div>
            <div style="padding-left:24px;">
                <input type="text" class="form-input tf-desc-input" data-idx="${idx}" placeholder="Description for ${Store.escapeHtml(row.tool_family)} (displayed on home page under title)..." value="${Store.escapeHtml(row.description || '')}" style="width:100%;font-size:0.875rem;padding:7px 10px;border-radius:6px;border:1px solid var(--border-subtle);background:var(--bg-input,#fff);">
            </div>
        </div>`).join("");

    if (window.lucide) lucide.createIcons({ nodes: [container] });

    container.querySelectorAll(".tf-enabled-cb").forEach(cb => {
        cb.addEventListener("change", () => {
            adminToolFamilyList[parseInt(cb.dataset.idx, 10)].enabled = cb.checked;
        });
    });

    container.querySelectorAll(".tf-desc-input").forEach(input => {
        input.addEventListener("input", () => {
            const i = parseInt(input.dataset.idx, 10);
            if (adminToolFamilyList[i]) {
                adminToolFamilyList[i].description = input.value;
            }
        });
    });

    container.querySelectorAll(".tf-move-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            const i = parseInt(btn.dataset.idx, 10);
            const newIdx = btn.dataset.dir === "up" ? i - 1 : i + 1;
            if (newIdx < 0 || newIdx >= adminToolFamilyList.length) return;
            [adminToolFamilyList[i], adminToolFamilyList[newIdx]] = [adminToolFamilyList[newIdx], adminToolFamilyList[i]];
            renderAdminToolFamilyList();
        });
    });
}

function loadAdminToolFamilies() {
    const container = document.getElementById("admin-tool-families-list");
    if (container) container.innerHTML = `<p style="color:var(--text-muted);">Loading…</p>`;

    Promise.all([
        Store.call("custom_webshop.api.catalog.get_all_tool_families"),
        Store.call("custom_webshop.api.catalog.get_display_tool_families"),
    ]).then(([allFamilies, displayFamilies]) => {
        const displayMap = new Map();
        (displayFamilies || []).forEach((f, i) => {
            const name = typeof f === "string" ? f : (f && f.tool_family);
            const desc = (typeof f === "object" && f && f.description) ? f.description : "";
            if (name) displayMap.set(name, { order: i, description: desc });
        });

        const inDisplay = (allFamilies || [])
            .filter(f => displayMap.has(f.tool_family))
            .sort((a, b) => displayMap.get(a.tool_family).order - displayMap.get(b.tool_family).order)
            .map(f => ({
                ...f,
                description: displayMap.get(f.tool_family).description || "",
                enabled: true
            }));

        const notInDisplay = (allFamilies || [])
            .filter(f => !displayMap.has(f.tool_family))
            .map(f => ({ ...f, description: "", enabled: false }));

        adminToolFamilyList = [...inDisplay, ...notInDisplay];
        renderAdminToolFamilyList();
    }).catch(() => {
        if (container) container.innerHTML = `<p style="color:#EF4444;">Failed to load tool families.</p>`;
    });
}

function initToolFamilyTab() {
    const saveBtn = document.getElementById("save-tool-families-btn");
    if (!saveBtn) return;

    saveBtn.addEventListener("click", () => {
        const payload = adminToolFamilyList
            .filter(f => f.enabled)
            .map(f => ({
                tool_family: f.tool_family,
                description: (f.description || "").trim()
            }));
        const statusEl = document.getElementById("save-tool-families-status");
        saveBtn.disabled = true;
        if (statusEl) statusEl.textContent = "Saving…";

        Store.call("custom_webshop.api.catalog.save_display_tool_families", {
            tool_family_names: JSON.stringify(payload),
        }).then(() => {
            Store.toast("Tool family display order and descriptions saved!", "success");
            if (statusEl) statusEl.textContent = "Saved.";
        }).catch(err => {
            Store.toast(err.message || Store.t("error_generic"), "error");
            if (statusEl) statusEl.textContent = "Error saving.";
        }).finally(() => {
            saveBtn.disabled = false;
            setTimeout(() => { if (statusEl) statusEl.textContent = ""; }, 3000);
        });
    });
}

/* ══════════════════════════════════════════════════════════════════════════
   BRAND DISPLAY MANAGER
   ══════════════════════════════════════════════════════════════════════════ */

let adminBrandList = [];

function renderAdminBrandList() {
    const container = document.getElementById("admin-brands-list");
    if (!container) return;

    if (!adminBrandList.length) {
        container.innerHTML = `<p style="color:var(--text-muted);">No brands found in your product catalog.</p>`;
        return;
    }

    container.innerHTML = adminBrandList.map((row, idx) => `
        <div class="admin-attr-row" data-idx="${idx}" style="display:flex;flex-direction:column;gap:8px;padding:12px 14px;border:1px solid var(--border-subtle);border-radius:8px;margin-bottom:10px;background:var(--bg-card,#fff);">
            <div style="display:flex;align-items:center;gap:12px;">
                <label style="display:flex;align-items:center;gap:8px;cursor:pointer;flex:1;min-width:0;">
                    <input type="checkbox" class="brand-enabled-cb" data-idx="${idx}" ${row.enabled ? "checked" : ""} style="width:16px;height:16px;accent-color:var(--primary-blue);">
                    <span style="font-weight:600;font-size:0.95rem;">${Store.escapeHtml(row.brand)}</span>
                </label>
                <div style="display:flex;gap:6px;flex-shrink:0;">
                    <button class="btn btn-secondary btn-sm brand-move-btn" data-idx="${idx}" data-dir="up" title="Move Up" ${idx === 0 ? "disabled" : ""}>
                        <i data-lucide="arrow-up" style="width:14px;height:14px;pointer-events:none;"></i>
                    </button>
                    <button class="btn btn-secondary btn-sm brand-move-btn" data-idx="${idx}" data-dir="down" title="Move Down" ${idx === adminBrandList.length - 1 ? "disabled" : ""}>
                        <i data-lucide="arrow-down" style="width:14px;height:14px;pointer-events:none;"></i>
                    </button>
                </div>
            </div>
            <div style="padding-left:24px;">
                <input type="text" class="form-input brand-desc-input" data-idx="${idx}" placeholder="Subtitle / description for ${Store.escapeHtml(row.brand)} (displayed on home page marquee card)..." value="${Store.escapeHtml(row.description || '')}" style="width:100%;font-size:0.875rem;padding:7px 10px;border-radius:6px;border:1px solid var(--border-subtle);background:var(--bg-input,#fff);">
            </div>
        </div>`).join("");

    if (window.lucide) lucide.createIcons({ nodes: [container] });

    container.querySelectorAll(".brand-enabled-cb").forEach(cb => {
        cb.addEventListener("change", () => {
            adminBrandList[parseInt(cb.dataset.idx, 10)].enabled = cb.checked;
        });
    });

    container.querySelectorAll(".brand-desc-input").forEach(input => {
        input.addEventListener("input", () => {
            const i = parseInt(input.dataset.idx, 10);
            if (adminBrandList[i]) {
                adminBrandList[i].description = input.value;
            }
        });
    });

    container.querySelectorAll(".brand-move-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            const i = parseInt(btn.dataset.idx, 10);
            const newIdx = btn.dataset.dir === "up" ? i - 1 : i + 1;
            if (newIdx < 0 || newIdx >= adminBrandList.length) return;
            [adminBrandList[i], adminBrandList[newIdx]] = [adminBrandList[newIdx], adminBrandList[i]];
            renderAdminBrandList();
        });
    });
}

function loadAdminBrands() {
    const container = document.getElementById("admin-brands-list");
    if (container) container.innerHTML = `<p style="color:var(--text-muted);">Loading…</p>`;

    Promise.all([
        Store.call("custom_webshop.api.catalog.get_all_brands"),
        Store.call("custom_webshop.api.catalog.get_display_brands"),
    ]).then(([allBrands, displayBrands]) => {
        const displayMap = new Map();
        (displayBrands || []).forEach((b, i) => {
            const name = typeof b === "string" ? b : (b && b.brand);
            const desc = (typeof b === "object" && b && b.description) ? b.description : "";
            if (name) displayMap.set(name, { order: i, description: desc });
        });

        const inDisplay = (allBrands || [])
            .filter(b => displayMap.has(b.brand))
            .sort((a, b) => displayMap.get(a.brand).order - displayMap.get(b.brand).order)
            .map(b => ({
                ...b,
                description: displayMap.get(b.brand).description || "",
                enabled: true
            }));

        const notInDisplay = (allBrands || [])
            .filter(b => !displayMap.has(b.brand))
            .map(b => ({ ...b, description: "", enabled: false }));

        adminBrandList = [...inDisplay, ...notInDisplay];
        renderAdminBrandList();
    }).catch(() => {
        if (container) container.innerHTML = `<p style="color:#EF4444;">Failed to load brands.</p>`;
    });
}

function initBrandTab() {
    const saveBtn = document.getElementById("save-brands-btn");
    if (!saveBtn) return;

    saveBtn.addEventListener("click", () => {
        const payload = adminBrandList
            .filter(b => b.enabled)
            .map(b => ({
                brand: b.brand,
                description: (b.description || "").trim()
            }));
        const statusEl = document.getElementById("save-brands-status");
        saveBtn.disabled = true;
        if (statusEl) statusEl.textContent = "Saving…";

        Store.call("custom_webshop.api.catalog.save_display_brands", {
            brand_names: JSON.stringify(payload),
        }).then(() => {
            Store.toast("Brand display order and descriptions saved!", "success");
            if (statusEl) statusEl.textContent = "Saved.";
        }).catch(err => {
            Store.toast(err.message || Store.t("error_generic"), "error");
            if (statusEl) statusEl.textContent = "Error saving.";
        }).finally(() => {
            saveBtn.disabled = false;
            setTimeout(() => { if (statusEl) statusEl.textContent = ""; }, 3000);
        });
    });
}

/* ══════════════════════════════════════════════════════════════════════════
   PRODUCT SPECIFICATIONS MANAGER
   ══════════════════════════════════════════════════════════════════════════ */

let adminProductSpecsList = [];

function renderAdminProductSpecsList() {
    const container = document.getElementById("admin-product-specs-list");
    if (!container) return;

    if (!adminProductSpecsList.length) {
        container.innerHTML = `<p style="color:var(--text-muted);">No specification attributes found in your product catalog.</p>`;
        return;
    }

    container.innerHTML = adminProductSpecsList.map((row, idx) => `
        <div class="admin-attr-row" data-idx="${idx}" style="display:flex;flex-direction:column;gap:8px;padding:12px 14px;border:1px solid var(--border-subtle);border-radius:8px;margin-bottom:10px;background:var(--bg-card,#fff);">
            <div style="display:flex;align-items:center;gap:12px;">
                <label style="display:flex;align-items:center;gap:8px;cursor:pointer;flex:1;min-width:0;">
                    <input type="checkbox" class="ps-enabled-cb" data-idx="${idx}" ${row.enabled ? "checked" : ""} style="width:16px;height:16px;accent-color:var(--primary-blue);">
                    <span style="font-weight:600;font-size:0.95rem;">${Store.escapeHtml(row.attribute)}</span>
                </label>
                <div style="display:flex;gap:6px;flex-shrink:0;">
                    <button class="btn btn-secondary btn-sm ps-move-btn" data-idx="${idx}" data-dir="up" title="Move Up" ${idx === 0 ? "disabled" : ""}>
                        <i data-lucide="arrow-up" style="width:14px;height:14px;pointer-events:none;"></i>
                    </button>
                    <button class="btn btn-secondary btn-sm ps-move-btn" data-idx="${idx}" data-dir="down" title="Move Down" ${idx === adminProductSpecsList.length - 1 ? "disabled" : ""}>
                        <i data-lucide="arrow-down" style="width:14px;height:14px;pointer-events:none;"></i>
                    </button>
                </div>
            </div>
            <div style="padding-left:24px;">
                <input type="text" class="form-input ps-label-input" data-idx="${idx}" placeholder="Custom customer-facing label (default: ${Store.escapeHtml(row.attribute)})..." value="${Store.escapeHtml(row.label || '')}" style="width:100%;font-size:0.875rem;padding:7px 10px;border-radius:6px;border:1px solid var(--border-subtle);background:var(--bg-input,#fff);">
            </div>
        </div>`).join("");

    if (window.lucide) lucide.createIcons({ nodes: [container] });

    container.querySelectorAll(".ps-enabled-cb").forEach(cb => {
        cb.addEventListener("change", () => {
            adminProductSpecsList[parseInt(cb.dataset.idx, 10)].enabled = cb.checked;
        });
    });

    container.querySelectorAll(".ps-label-input").forEach(input => {
        input.addEventListener("input", () => {
            const i = parseInt(input.dataset.idx, 10);
            if (adminProductSpecsList[i]) {
                adminProductSpecsList[i].label = input.value;
            }
        });
    });

    container.querySelectorAll(".ps-move-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            const i = parseInt(btn.dataset.idx, 10);
            const newIdx = btn.dataset.dir === "up" ? i - 1 : i + 1;
            if (newIdx < 0 || newIdx >= adminProductSpecsList.length) return;
            [adminProductSpecsList[i], adminProductSpecsList[newIdx]] = [adminProductSpecsList[newIdx], adminProductSpecsList[i]];
            renderAdminProductSpecsList();
        });
    });
}

function loadAdminProductSpecs() {
    const container = document.getElementById("admin-product-specs-list");
    if (container) container.innerHTML = `<p style="color:var(--text-muted);">Loading…</p>`;

    Store.call("custom_webshop.api.catalog.get_display_product_specs_config")
        .then(config => {
            adminProductSpecsList = (config || []).map(row => ({
                attribute: row.attribute,
                enabled: row.enabled !== false,
                label: row.label || row.attribute
            }));
            renderAdminProductSpecsList();
        })
        .catch(() => {
            if (container) container.innerHTML = `<p style="color:#EF4444;">Failed to load specification attributes.</p>`;
        });
}

function initProductSpecsTab() {
    const saveBtn = document.getElementById("save-product-specs-btn");
    if (!saveBtn) return;

    saveBtn.addEventListener("click", () => {
        const payload = adminProductSpecsList.map(item => ({
            attribute: item.attribute,
            enabled: Boolean(item.enabled),
            label: (item.label || "").trim()
        }));
        const statusEl = document.getElementById("save-product-specs-status");
        saveBtn.disabled = true;
        if (statusEl) statusEl.textContent = "Saving…";

        Store.call("custom_webshop.api.catalog.save_display_product_specs_config", {
            config: JSON.stringify(payload),
        }).then(() => {
            Store.toast("Product specifications settings saved!", "success");
            if (statusEl) statusEl.textContent = "Saved.";
        }).catch(err => {
            Store.toast(err.message || Store.t("error_generic"), "error");
            if (statusEl) statusEl.textContent = "Error saving.";
        }).finally(() => {
            saveBtn.disabled = false;
            setTimeout(() => { if (statusEl) statusEl.textContent = ""; }, 3000);
        });
    });
}

function initConfigBackupButtons() {
    const exportBtn = document.getElementById("export-webshop-config-btn");
    const importBtn = document.getElementById("import-webshop-config-btn");
    const fileInput = document.getElementById("import-webshop-config-file");

    if (exportBtn) {
        exportBtn.addEventListener("click", () => {
            exportBtn.disabled = true;
            Store.call("custom_webshop.api.catalog.export_webshop_display_config")
                .then(data => {
                    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
                    const url = URL.createObjectURL(blob);
                    const a = document.createElement("a");
                    const dateStr = new Date().toISOString().slice(0, 10);
                    a.href = url;
                    a.download = `cncleaders_webshop_config_${dateStr}.json`;
                    document.body.appendChild(a);
                    a.click();
                    a.remove();
                    URL.revokeObjectURL(url);
                    Store.toast("Configuration exported as JSON.", "success");
                })
                .catch(err => Store.toast(err.message || "Failed to export config.", "error"))
                .finally(() => { exportBtn.disabled = false; });
        });
    }

    if (importBtn && fileInput) {
        importBtn.addEventListener("click", () => {
            fileInput.value = "";
            fileInput.click();
        });

        fileInput.addEventListener("change", () => {
            const file = fileInput.files?.[0];
            if (!file) return;
            const reader = new FileReader();
            reader.onload = () => {
                importBtn.disabled = true;
                Store.call("custom_webshop.api.catalog.import_webshop_display_config", {
                    payload: String(reader.result || ""),
                })
                    .then(res => {
                        const count = Array.isArray(res?.updated) ? res.updated.length : 0;
                        Store.toast(`Imported ${count} config section(s) successfully!`, "success");
                        const activeTab = document.querySelector(".admin-menu-link.active")?.dataset?.tab;
                        if (activeTab === "toolfamilies") loadAdminToolFamilies();
                        if (activeTab === "brands") loadAdminBrands();
                        if (activeTab === "productspecs") loadAdminProductSpecs();
                        if (activeTab === "catalogfilters" && window.loadAdminCatalogFilters) window.loadAdminCatalogFilters();
                    })
                    .catch(err => Store.toast(err.message || "Failed to import config JSON.", "error"))
                    .finally(() => { importBtn.disabled = false; });
            };
            reader.readAsText(file);
        });
    }
}

/* ── Entry point ─────────────────────────────────────────────────────────── */
document.addEventListener("DOMContentLoaded", () => {
    Store.init();
    Store.initNavbarScroll();
    initAdminTabs();
    initAdminSlideForm();
    initSlidePreview();
    initSlideImagePicker();
    initToolFamilyTab();
    initBrandTab();
    initProductSpecsTab();
    initConfigBackupButtons();
    // Load data for the default (first) tab
    loadAdminSlides();
});
