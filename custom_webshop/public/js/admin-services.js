/* ==========================================================================
   CNCLeaders — Admin: Services Manager
   Manages Webshop Service records rendered in the /shop Services section.
   Depends on: store.js
   Uses: custom_webshop.api.services.*
   ========================================================================== */

(() => {
    const LUCIDE_ICONS = {
        "صيانة ⚙": "settings",
        "سن بنط 🔧": "wrench",
        "هندسة 📐": "compass",
        "تركيب 🏭": "factory",
    };

    const ICON_GLYPHS = {
        "صيانة ⚙": "⚙",
        "سن بنط 🔧": "🔧",
        "هندسة 📐": "📐",
        "تركيب 🏭": "🏭",
    };

    const COLOR_LABELS = {
        blue: "Blue",
        amber: "Amber",
        emerald: "Emerald",
    };

    let adminServices = [];
    let serviceWaSettings = null;
    let updatePreviewFn = null;
    let adminPhonePicker = null;

    function getServiceFormFields() {
        return {
            editing: document.getElementById("service-editing-name"),
            title: document.getElementById("service-title"),
            description: document.getElementById("service-description"),
            features: document.getElementById("service-features"),
            iconType: document.getElementById("service-icon-type"),
            accentColor: document.getElementById("service-accent-color"),
            sequence: document.getElementById("service-sequence"),
            isActive: document.getElementById("service-is-active"),
            notifyPhone: document.getElementById("service-notify-phone"),
            notifyGroupJid: document.getElementById("service-notify-group-jid"),
            notifyGroupName: document.getElementById("service-notify-group-name"),
            waGroupSelect: document.getElementById("service-wa-group-select"),
            image: document.getElementById("service-image-url"),
            imageFit: document.getElementById("service-image-fit"),
            imagePos: document.getElementById("service-image-position"),
            heading: document.getElementById("service-form-heading"),
            submitBtn: document.getElementById("service-submit-btn"),
            cancelBtn: document.getElementById("cancel-service-edit-btn"),
        };
    }

    function setServiceImage(fileUrl, fileName) {
        const hiddenInput = document.getElementById("service-image-url");
        const thumbImg = document.getElementById("service-selected-thumb");
        const placeholderIcon = document.getElementById("service-selected-placeholder-icon");
        const nameEl = document.getElementById("service-selected-name");
        const pathEl = document.getElementById("service-selected-path");
        const clearBtn = document.getElementById("clear-service-image-btn");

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

    function nextSequenceValue() {
        if (!adminServices.length) return 1;
        return Math.max(...adminServices.map(s => parseInt(s.sequence, 10) || 0)) + 1;
    }

    function parseFeatureLines(raw) {
        return (raw || "")
            .split(/\r?\n/)
            .map(line => line.trim())
            .filter(Boolean);
    }

    function renderAdminServicesTable(list) {
        const tbody = document.getElementById("admin-services-rows");
        if (!tbody) return;

        if (!list || !list.length) {
            tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--text-muted);padding:24px;">No services added yet. Add your first service above to display it on the shop page.</td></tr>`;
            return;
        }

        tbody.innerHTML = list.map((srv, idx) => {
            const safeName = Store.escapeHtml(srv.name);
            const glyph = Store.escapeHtml(srv.icon_glyph || ICON_GLYPHS[srv.icon_type] || "⚙");
            const colorClass = ["blue", "amber", "emerald"].includes(srv.accent_color) ? srv.accent_color : "blue";
            const colorLabel = COLOR_LABELS[colorClass] || "Blue";
            const title = Store.escapeHtml(srv.service_title || "—");
            const desc = Store.escapeHtml(srv.description || "");
            const notifyPhone = Store.escapeHtml(srv.notify_phone || "");
            const notifyGroup = Store.escapeHtml(srv.notify_group_name || srv.notify_group_jid || "");
            const bgImg = Store.escapeHtml(srv.background_image || "");
            const featuresCount = Array.isArray(srv.features) ? srv.features.length : 0;
            const active = Boolean(srv.is_active);
            const statusBadge = active
                ? `<span style="display:inline-block;padding:3px 10px;border-radius:999px;font-size:0.75rem;font-weight:700;background:#ecfdf5;color:#059669;">Active</span>`
                : `<span style="display:inline-block;padding:3px 10px;border-radius:999px;font-size:0.75rem;font-weight:700;background:#f1f5f9;color:#64748b;">Hidden</span>`;

            return `
            <tr data-service-name="${safeName}">
                <td style="font-weight:700;color:var(--primary-blue);">${srv.sequence || idx + 1}</td>
                <td>
                    <div style="display:flex;align-items:center;gap:8px;">
                        ${bgImg
                            ? `<img src="${bgImg}" alt="" style="width:42px;height:36px;object-fit:cover;border-radius:8px;border:1px solid var(--border-subtle);flex-shrink:0;">`
                            : `<span class="cnc-service-icon icon-${colorClass}" style="width:36px;height:36px;margin-bottom:0;font-size:16px;flex-shrink:0;">${glyph}</span>`}
                        <div style="font-size:0.78rem;color:var(--text-muted);">
                            <div>${Store.escapeHtml(srv.icon_type || "")}</div>
                            <div>${colorLabel}${bgImg ? ` · ${Store.escapeHtml(srv.image_fit || "contain")}` : ""}</div>
                        </div>
                    </div>
                </td>
                <td>
                    <div style="font-weight:700;font-size:0.92rem;">${title}</div>
                    ${desc ? `<div style="font-size:0.78rem;color:var(--text-muted);margin-top:3px;max-width:340px;">${desc}</div>` : ""}
                    <div style="font-size:0.74rem;color:var(--primary-blue);margin-top:4px;">${featuresCount} feature${featuresCount === 1 ? "" : "s"}${notifyGroup ? ` · <span style="color:#059669;">Group: ${notifyGroup}</span>` : ""}${notifyPhone ? ` · <span dir="ltr" style="color:var(--text-muted);">Sender: ${notifyPhone}</span>` : ""}</div>
                </td>
                <td>
                    <button type="button" class="btn btn-secondary btn-sm svc-toggle-btn" data-name="${safeName}" data-active="${active ? 1 : 0}" title="Toggle Active / Hidden" style="padding:4px 8px;">
                        ${statusBadge}
                    </button>
                </td>
                <td>
                    <div style="display:flex;gap:6px;">
                        <button type="button" class="btn btn-secondary btn-sm svc-edit-btn" data-name="${safeName}" title="Edit">
                            <i data-lucide="pencil" style="width:14px;height:14px;pointer-events:none;"></i>
                        </button>
                        <button type="button" class="btn btn-secondary btn-sm svc-move-btn" data-name="${safeName}" data-dir="up" title="Move Up" ${idx === 0 ? "disabled" : ""}>
                            <i data-lucide="arrow-up" style="width:14px;height:14px;pointer-events:none;"></i>
                        </button>
                        <button type="button" class="btn btn-secondary btn-sm svc-move-btn" data-name="${safeName}" data-dir="down" title="Move Down" ${idx === list.length - 1 ? "disabled" : ""}>
                            <i data-lucide="arrow-down" style="width:14px;height:14px;pointer-events:none;"></i>
                        </button>
                        <button type="button" class="btn btn-secondary btn-sm svc-delete-btn" data-name="${safeName}" style="color:#EF4444;" title="Delete">
                            <i data-lucide="trash-2" style="width:14px;height:14px;pointer-events:none;"></i>
                        </button>
                    </div>
                </td>
            </tr>`;
        }).join("");

        if (window.lucide) lucide.createIcons({ nodes: [tbody] });
    }

    function getDefaultWhatsAppConfig() {
        const defaultPhone =
            (serviceWaSettings?.sender_phone || "").trim() ||
            adminServices.find(s => (s.notify_phone || "").trim())?.notify_phone ||
            "";
        const withGroup = adminServices.find(s => (s.notify_group_jid || "").trim());
        const defaultGroupJid =
            (serviceWaSettings?.default_group_jid || "").trim() ||
            withGroup?.notify_group_jid ||
            "";
        return {
            notifyPhone: defaultPhone,
            notifyGroupJid: defaultGroupJid,
            notifyGroupName: defaultGroupJid === withGroup?.notify_group_jid ? (withGroup?.notify_group_name || "") : "",
        };
    }

    function loadServiceWhatsAppSettings() {
        return Store.call("custom_webshop.api.services.get_service_whatsapp_settings")
            .then(cfg => {
                serviceWaSettings = cfg || {};
                const baseUrlEl = document.getElementById("svc-wa-base-url");
                const instEl = document.getElementById("svc-wa-instance");
                const keyEl = document.getElementById("svc-wa-api-key");
                const keyHint = document.getElementById("svc-wa-key-hint");
                const senderEl = document.getElementById("svc-wa-default-sender");
                const groupEl = document.getElementById("svc-wa-default-group");
                const enabledEl = document.getElementById("svc-wa-enabled");
                const badgeEl = document.getElementById("service-wa-settings-badge");

                if (baseUrlEl) baseUrlEl.value = cfg.evolution_api_base_url || "";
                if (instEl) instEl.value = cfg.evolution_instance_name || "";
                if (keyEl) {
                    keyEl.value = "";
                    keyEl.placeholder = cfg.has_api_key ? "•••••••• (saved — leave blank to keep)" : "Enter API key";
                }
                if (keyHint) keyHint.textContent = cfg.has_api_key ? "(saved)" : "(required)";
                if (senderEl) senderEl.value = cfg.sender_phone || "";
                if (groupEl) groupEl.value = cfg.default_group_jid || "";
                if (enabledEl) enabledEl.checked = Boolean(cfg.enabled);
                if (badgeEl) {
                    const ready = cfg.enabled && cfg.evolution_api_base_url && cfg.evolution_instance_name && cfg.has_api_key;
                    badgeEl.textContent = ready
                        ? `Connected (${cfg.evolution_instance_name})`
                        : "Not configured yet";
                    badgeEl.style.color = ready ? "#059669" : "#d97706";
                }
            })
            .catch(() => {});
    }

    function applyDefaultWhatsAppToForm(fields) {
        const defaults = getDefaultWhatsAppConfig();
        if (defaults.notifyPhone) {
            if (adminPhonePicker) adminPhonePicker.setFullPhone(defaults.notifyPhone);
            else if (fields.notifyPhone) fields.notifyPhone.value = defaults.notifyPhone;
        } else {
            if (adminPhonePicker) adminPhonePicker.reset();
            else if (fields.notifyPhone) fields.notifyPhone.value = "";
        }
        if (fields.notifyGroupJid) fields.notifyGroupJid.value = defaults.notifyGroupJid;
        if (fields.notifyGroupName) fields.notifyGroupName.value = defaults.notifyGroupName;
        if (fields.waGroupSelect) fields.waGroupSelect.value = defaults.notifyGroupJid;
    }

    window.loadAdminServices = function() {
        const tbody = document.getElementById("admin-services-rows");
        if (tbody && !adminServices.length) {
            tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--text-muted);padding:24px;">Loading services…</td></tr>`;
        }
        Promise.allSettled([
            loadServiceWhatsAppSettings(),
            Store.call("custom_webshop.api.services.get_services", { include_inactive: 1 })
                .then(data => {
                    adminServices = Array.isArray(data) ? data : [];
                    renderAdminServicesTable(adminServices);
                    const navServicesItem = document.getElementById("nav-services-item");
                    if (navServicesItem) {
                        navServicesItem.style.display = adminServices.some(s => s.is_active) ? "" : "none";
                    }
                })
                .catch(() => {
                    adminServices = [];
                    renderAdminServicesTable([]);
                }),
        ]).then(() => {
            const fields = getServiceFormFields();
            if (fields.editing && !fields.editing.value) {
                if (fields.sequence) fields.sequence.value = nextSequenceValue();
                if (!fields.notifyPhone?.value?.trim() && !fields.notifyGroupJid?.value?.trim()) {
                    applyDefaultWhatsAppToForm(fields);
                }
            }
        });
    };

    function resetServiceForm() {
        const form = document.getElementById("admin-add-service-form");
        if (form) form.reset();
        const fields = getServiceFormFields();
        if (fields.editing) fields.editing.value = "";
        if (fields.iconType) fields.iconType.value = "صيانة ⚙";
        if (fields.accentColor) fields.accentColor.value = "blue";
        if (fields.sequence) fields.sequence.value = nextSequenceValue();
        if (fields.isActive) fields.isActive.checked = true;
        if (fields.imageFit) fields.imageFit.value = "contain";
        if (fields.imagePos) fields.imagePos.value = "auto";
        setServiceImage("", "");
        applyDefaultWhatsAppToForm(fields);
        if (fields.heading) fields.heading.textContent = "Add Service Card";
        if (fields.submitBtn) {
            fields.submitBtn.innerHTML = '<i data-lucide="plus-circle" class="btn-icon"></i> Add Service';
            if (window.lucide) lucide.createIcons({ nodes: [fields.submitBtn] });
        }
        if (fields.cancelBtn) fields.cancelBtn.style.display = "none";
        if (updatePreviewFn) updatePreviewFn();
    }

    function editService(serviceName) {
        const srv = adminServices.find(s => s.name === serviceName);
        if (!srv) return;
        const fields = getServiceFormFields();
        if (fields.editing) fields.editing.value = srv.name;
        if (fields.title) fields.title.value = srv.service_title || "";
        if (fields.description) fields.description.value = srv.description || "";
        if (fields.features) fields.features.value = srv.features_text || (srv.features || []).join("\n");
        if (fields.iconType) fields.iconType.value = srv.icon_type || "صيانة ⚙";
        if (fields.accentColor) fields.accentColor.value = srv.accent_color || "blue";
        if (fields.sequence) fields.sequence.value = srv.sequence || 1;
        if (fields.isActive) fields.isActive.checked = Boolean(srv.is_active);
        if (fields.imageFit) fields.imageFit.value = srv.image_fit || "contain";
        if (fields.imagePos) fields.imagePos.value = srv.image_position || "auto";
        setServiceImage(srv.background_image || "", "");
        if (adminPhonePicker) adminPhonePicker.setFullPhone(srv.notify_phone || "");
        else if (fields.notifyPhone) fields.notifyPhone.value = srv.notify_phone || "";
        if (fields.notifyGroupJid) fields.notifyGroupJid.value = srv.notify_group_jid || "";
        if (fields.notifyGroupName) fields.notifyGroupName.value = srv.notify_group_name || "";
        if (fields.waGroupSelect) fields.waGroupSelect.value = srv.notify_group_jid || "";
        if (fields.heading) fields.heading.textContent = "Edit Service Card";
        if (fields.submitBtn) {
            fields.submitBtn.innerHTML = '<i data-lucide="save" class="btn-icon"></i> Save Service Changes';
            if (window.lucide) lucide.createIcons({ nodes: [fields.submitBtn] });
        }
        if (fields.cancelBtn) fields.cancelBtn.style.display = "";
        if (updatePreviewFn) updatePreviewFn();
        document.getElementById("admin-add-service-form")?.scrollIntoView({ behavior: "smooth", block: "start" });
    }

    function moveService(serviceName, direction) {
        const idx = adminServices.findIndex(s => s.name === serviceName);
        if (idx < 0) return;
        const newIdx = direction === "up" ? idx - 1 : idx + 1;
        if (newIdx < 0 || newIdx >= adminServices.length) return;
        [adminServices[idx], adminServices[newIdx]] = [adminServices[newIdx], adminServices[idx]];
        adminServices.forEach((s, i) => { s.sequence = i + 1; });
        renderAdminServicesTable(adminServices);

        Store.call("custom_webshop.api.services.reorder_services", {
            service_names: JSON.stringify(adminServices.map(s => s.name)),
        }).catch(err => {
            Store.toast(err.message || Store.t("error_generic"), "error");
            window.loadAdminServices();
        });
    }

    function toggleServiceActive(serviceName, currentActive) {
        const nextActive = currentActive ? 0 : 1;
        Store.call("custom_webshop.api.services.toggle_service_active", {
            service_name: serviceName,
            is_active: nextActive,
        }).then(() => {
            Store.toast(nextActive ? "Service activated." : "Service hidden.", "info");
            window.loadAdminServices();
        }).catch(err => Store.toast(err.message || Store.t("error_generic"), "error"));
    }

    function deleteService(serviceName) {
        if (!confirm("Delete this service card?")) return;
        Store.call("custom_webshop.api.services.delete_service", { service_name: serviceName })
            .then(() => {
                const fields = getServiceFormFields();
                if (fields.editing && fields.editing.value === serviceName) {
                    resetServiceForm();
                }
                Store.toast("Service deleted.", "info");
                window.loadAdminServices();
            })
            .catch(err => Store.toast(err.message || Store.t("error_generic"), "error"));
    }

    function initServicePreview() {
        const fields = getServiceFormFields();
        const previewCard = document.getElementById("service-preview-card");
        const previewBg = document.getElementById("service-preview-bg");
        const previewMedia = document.getElementById("service-preview-media");
        const previewMediaBlur = document.getElementById("service-preview-media-blur");
        const previewImg = document.getElementById("service-preview-img");
        const previewIcon = document.getElementById("service-preview-icon");
        const previewTitle = document.getElementById("service-preview-title");
        const previewDesc = document.getElementById("service-preview-description");
        const previewFeatures = document.getElementById("service-preview-features");
        if (!previewIcon || !previewTitle) return;

        function update() {
            const iconVal = fields.iconType?.value || "صيانة ⚙";
            const colorVal = ["blue", "amber", "emerald"].includes(fields.accentColor?.value)
                ? fields.accentColor.value
                : "blue";
            previewIcon.innerHTML = `<i data-lucide="${LUCIDE_ICONS[iconVal] || "settings"}"></i>`;
            previewIcon.className = `cnc-service-icon icon-${colorVal}`;
            if (window.lucide) lucide.createIcons({ nodes: [previewIcon] });

            const imgUrl = fields.image?.value?.trim() || "";
            const fit = fields.imageFit?.value === "cover" ? "cover" : "contain";
            const validPositions = ["auto", "center", "top", "bottom", "left", "right"];
            const pos = validPositions.includes(fields.imagePos?.value) ? fields.imagePos.value : "auto";

            if (previewCard) {
                previewCard.className = imgUrl
                    ? `cnc-service-card has-bg-image cnc-service-card--${fit} cnc-service-card--pos-${pos}`
                    : "cnc-service-card";
            }
            if (previewBg) {
                previewBg.style.display = "none";
                previewBg.style.backgroundImage = "";
            }
            if (previewMedia && previewImg) {
                if (imgUrl) {
                    previewMedia.style.display = "flex";
                    previewImg.src = imgUrl;
                    if (previewMediaBlur) {
                        previewMediaBlur.style.backgroundImage = fit === "contain" ? `url('${imgUrl}')` : "";
                    }
                } else {
                    previewMedia.style.display = "none";
                    previewImg.removeAttribute("src");
                    if (previewMediaBlur) previewMediaBlur.style.backgroundImage = "";
                }
            }

            previewTitle.textContent = fields.title?.value?.trim() || "عنوان الخدمة";
            previewDesc.textContent = fields.description?.value?.trim() || "وصف الخدمة يظهر هنا بالشكل الفعلي على المتجر.";

            const lines = parseFeatureLines(fields.features?.value);
            if (previewFeatures) {
                if (lines.length) {
                    previewFeatures.innerHTML = lines.map(line => `<li>${Store.escapeHtml(line)}</li>`).join("");
                    previewFeatures.style.display = "";
                } else {
                    previewFeatures.innerHTML = "";
                    previewFeatures.style.display = "none";
                }
            }
        }

        updatePreviewFn = update;
        [fields.title, fields.description, fields.features, fields.iconType, fields.accentColor, fields.image, fields.imageFit, fields.imagePos].forEach(el => {
            if (!el) return;
            el.addEventListener("input", update);
            el.addEventListener("change", update);
        });
        update();
    }

    function initServicesTab() {
        const form = document.getElementById("admin-add-service-form");
        const tbody = document.getElementById("admin-services-rows");
        const cancelBtn = document.getElementById("cancel-service-edit-btn");
        const openImgBtn = document.getElementById("open-service-image-picker-btn");
        const clearImgBtn = document.getElementById("clear-service-image-btn");
        adminPhonePicker = Store.initPhonePicker({
            rootEl: document.getElementById("adminServicePhonePicker"),
            inputEl: document.getElementById("service-notify-phone"),
            optional: true,
        });

        if (openImgBtn) {
            openImgBtn.addEventListener("click", () => {
                if (window.openAdminImagePicker) {
                    window.openAdminImagePicker(setServiceImage);
                }
            });
        }
        if (clearImgBtn) {
            clearImgBtn.addEventListener("click", () => setServiceImage("", ""));
        }

        if (cancelBtn) {
            cancelBtn.addEventListener("click", resetServiceForm);
        }

        const waSettingsForm = document.getElementById("admin-service-wa-settings-form");
        if (waSettingsForm) {
            waSettingsForm.addEventListener("submit", e => {
                e.preventDefault();
                const saveBtn = document.getElementById("save-svc-wa-settings-btn");
                const baseUrl = document.getElementById("svc-wa-base-url")?.value?.trim() || "";
                const instanceName = document.getElementById("svc-wa-instance")?.value?.trim() || "";
                const apiKey = document.getElementById("svc-wa-api-key")?.value?.trim() || "";
                const defaultSender = document.getElementById("svc-wa-default-sender")?.value?.trim() || "";
                const defaultGroup = document.getElementById("svc-wa-default-group")?.value?.trim() || "";
                const enabled = document.getElementById("svc-wa-enabled")?.checked ? 1 : 0;

                if (defaultGroup && !defaultGroup.endsWith("@g.us")) {
                    Store.toast("Default Target Group ID must end with @g.us.", "error");
                    return;
                }

                if (saveBtn) saveBtn.disabled = true;
                Store.call("custom_webshop.api.services.save_service_whatsapp_settings", {
                    enabled,
                    evolution_api_base_url: baseUrl,
                    evolution_instance_name: instanceName,
                    evolution_api_key: apiKey || null,
                    sender_phone: defaultSender,
                    default_group_jid: defaultGroup,
                })
                    .then(() => {
                        Store.toast("Dedicated Services WhatsApp settings saved!", "success");
                        return loadServiceWhatsAppSettings();
                    })
                    .then(() => {
                        const fields = getServiceFormFields();
                        if (fields.editing && !fields.editing.value) {
                            applyDefaultWhatsAppToForm(fields);
                        }
                    })
                    .catch(err => Store.toast(err.message || "Failed to save WhatsApp settings.", "error"))
                    .finally(() => {
                        if (saveBtn) saveBtn.disabled = false;
                    });
            });
        }

        const loadGroupsBtn = document.getElementById("load-wa-groups-btn");
        const testGroupBtn = document.getElementById("test-wa-group-btn");
        const waGroupSelect = document.getElementById("service-wa-group-select");
        const groupJidInput = document.getElementById("svc-wa-default-group");
        const senderInput = document.getElementById("svc-wa-default-sender");

        if (waGroupSelect) {
            waGroupSelect.addEventListener("change", () => {
                if (groupJidInput) groupJidInput.value = waGroupSelect.value || "";
            });
        }

        if (loadGroupsBtn) {
            loadGroupsBtn.addEventListener("click", () => {
                const senderPhone = senderInput?.value?.trim() || "";
                loadGroupsBtn.disabled = true;
                Store.call("custom_webshop.api.services.get_whatsapp_groups", { sender_phone: senderPhone })
                    .then(res => {
                        const groups = Array.isArray(res?.groups) ? res.groups : [];
                        if (!groups.length) {
                            Store.toast("No WhatsApp groups found on this Evolution API instance.", "info");
                            return;
                        }
                        if (waGroupSelect) {
                            const currentVal = groupJidInput?.value?.trim() || "";
                            waGroupSelect.innerHTML = `<option value="">— Select WhatsApp Group (${groups.length}) —</option>` +
                                groups.map(g => `<option value="${Store.escapeHtml(g.jid)}" data-subject="${Store.escapeHtml(g.subject)}">${Store.escapeHtml(g.subject)}</option>`).join("");
                            waGroupSelect.style.display = "block";
                            if (currentVal) waGroupSelect.value = currentVal;
                        }
                        Store.toast(`Loaded ${groups.length} WhatsApp group(s) from ${res.instance || "Evolution API"}.`, "success");
                    })
                    .catch(err => Store.toast(err.message || "Could not load WhatsApp groups.", "error"))
                    .finally(() => {
                        loadGroupsBtn.disabled = false;
                    });
            });
        }

        if (testGroupBtn) {
            testGroupBtn.addEventListener("click", () => {
                const groupJid = groupJidInput?.value?.trim() || "";
                if (!groupJid || !groupJid.endsWith("@g.us")) {
                    Store.toast("Enter or select a valid WhatsApp Group ID ending with @g.us first.", "error");
                    groupJidInput?.focus();
                    return;
                }
                const senderPhone = senderInput?.value?.trim() || "";
                testGroupBtn.disabled = true;
                Store.call("custom_webshop.api.services.send_test_whatsapp_group_message", {
                    group_jid: groupJid,
                    sender_phone: senderPhone,
                    service_title: "Webshop Services",
                })
                    .then(res => Store.toast(res?.message || "Test message sent!", "success"))
                    .catch(err => Store.toast(err.message || "Failed to send test message.", "error"))
                    .finally(() => {
                        testGroupBtn.disabled = false;
                    });
            });
        }

        if (tbody) {
            tbody.addEventListener("click", e => {
                const editBtn = e.target.closest(".svc-edit-btn");
                if (editBtn) return editService(editBtn.dataset.name);

                const moveBtn = e.target.closest(".svc-move-btn");
                if (moveBtn) return moveService(moveBtn.dataset.name, moveBtn.dataset.dir);

                const toggleBtn = e.target.closest(".svc-toggle-btn");
                if (toggleBtn) return toggleServiceActive(toggleBtn.dataset.name, parseInt(toggleBtn.dataset.active, 10));

                const deleteBtn = e.target.closest(".svc-delete-btn");
                if (deleteBtn) return deleteService(deleteBtn.dataset.name);
            });
        }

        if (!form) return;
        form.addEventListener("submit", e => {
            e.preventDefault();
            const fields = getServiceFormFields();
            const serviceTitle = fields.title?.value?.trim() || "";
            if (!serviceTitle) {
                Store.toast("Please enter a service title.", "error");
                return;
            }

            if (adminPhonePicker) {
                const phoneCheck = adminPhonePicker.validate();
                if (!phoneCheck.ok) {
                    Store.toast(phoneCheck.message, "error");
                    fields.notifyPhone?.focus();
                    return;
                }
            }

            const serviceName = fields.editing?.value?.trim() || null;
            const btn = fields.submitBtn;
            if (btn) {
                btn.disabled = true;
                btn.textContent = Store.t("loading");
            }

            const notifyPhone = adminPhonePicker ? adminPhonePicker.getFullValue() : (fields.notifyPhone?.value?.trim() || "");
            const notifyCountry = adminPhonePicker ? adminPhonePicker.getCountryCode() : "EG";
            const notifyCountryName = adminPhonePicker ? adminPhonePicker.getCountryName() : "Egypt";
            const notifyGroupJid = fields.notifyGroupJid?.value?.trim() || "";
            const notifyGroupName = fields.notifyGroupName?.value?.trim() || "";

            if (notifyGroupJid && !notifyGroupJid.endsWith("@g.us")) {
                Store.toast("WhatsApp Group ID must end with @g.us.", "error");
                fields.notifyGroupJid?.focus();
                if (btn) btn.disabled = false;
                return;
            }

            Store.call("custom_webshop.api.services.save_service", {
                service_title: serviceTitle,
                description: fields.description?.value?.trim() || "",
                features: fields.features?.value || "",
                icon_type: fields.iconType?.value || "صيانة ⚙",
                accent_color: fields.accentColor?.value || "blue",
                sequence: parseInt(fields.sequence?.value, 10) || 1,
                is_active: fields.isActive?.checked ? 1 : 0,
                notify_phone: notifyPhone,
                notify_phone_country: notifyCountry,
                notify_phone_country_name: notifyCountryName,
                notify_group_jid: notifyGroupJid,
                notify_group_name: notifyGroupName,
                background_image: fields.image?.value?.trim() || "",
                image_fit: fields.imageFit?.value || "contain",
                image_position: fields.imagePos?.value || "auto",
                service_name: serviceName,
            }).then(() => {
                Store.toast(serviceName ? "Service updated successfully!" : "Service added successfully!", "success");
                resetServiceForm();
                window.loadAdminServices();
            }).catch(err => {
                Store.toast(err.message || Store.t("error_generic"), "error");
            }).finally(() => {
                if (btn) {
                    btn.disabled = false;
                    const isEditing = Boolean(fields.editing?.value?.trim());
                    btn.innerHTML = isEditing
                        ? '<i data-lucide="save" class="btn-icon"></i> Save Service Changes'
                        : '<i data-lucide="plus-circle" class="btn-icon"></i> Add Service';
                    if (window.lucide) lucide.createIcons({ nodes: [btn] });
                }
            });
        });
    }

    document.addEventListener("DOMContentLoaded", () => {
        initServicePreview();
        initServicesTab();
    });
})();

