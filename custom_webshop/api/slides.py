"""
Hero Slideshow API — backed by Website Slideshow doctype.

The shop page uses a single Website Slideshow named "CNCLeaders Hero".
This module provides guest-accessible read and manager-restricted write endpoints.
"""

import json

import frappe
from frappe import _

SLIDESHOW_NAME = "CNCLeaders Hero"

DEFAULT_HERO_SLIDES = [
    {
        "eyebrow": "هندسة وحلول CNC فائقة الدقة",
        "title": "أدوات قطع ومكونات صناعية مصممة لأعلى كفاءة تشغيل",
        "subtitle": "الموزع المعتمد لبنط الراوتر الكاربيد، أدوات التفريز، ومستلزمات ماكينات الـ CNC ذات الجودة العالية.",
        "link": "/catalog",
        "image": "/assets/custom_webshop/images/assets/Aluminum%20and%20metal.jpeg",
        "image_fit": "cover",
        "image_position": "center",
    },
    {
        "eyebrow": "أدوات قطع كاربيد متطورة",
        "title": "بنط تفريز وأدوات توجيه كاربيد عالية التحمل",
        "subtitle": "تشكيلة واسعة من بنط الألومنيوم والأخشاب والرخام بمختلف الأقطار والمواصفات المعتمدة.",
        "link": "/catalog?tool_families=SEM,EM,FEM",
        "image": "/assets/custom_webshop/images/assets/Wood%20and%20mdf.jpeg",
        "image_fit": "cover",
        "image_position": "center",
    },
]

def _safe_url(url, default="/catalog"):
    """Allow only http(s), internal paths, tel: and mailto: links."""
    value = (url or "").strip()
    if not value:
        return default
    lower = value.lower()
    if lower.startswith(("https://", "http://", "tel:", "mailto:")):
        return value
    if value.startswith("/") and not value.startswith("//"):
        return value
    if value.startswith("#"):
        return value
    return default


def _validate_url(url):
    """Reject unsafe hero links at save time with a clear message."""
    value = (url or "").strip()
    if not value:
        return
    if _safe_url(value, default=None) is None:
        frappe.throw(_("رابط غير صالح: {0}. استخدم رابط يبدأ بـ https:// أو صفحة داخلية تبدأ بـ /").format(value))

@frappe.whitelist()
def is_slide_admin():
	"""Return True if the current user may manage hero slides."""
	if frappe.session.user == "Guest":
		return False
	roles = frappe.get_roles()
	return "System Manager" in roles or "Website Manager" in roles


def _get_or_create_slideshow():
    """Return the hero slideshow doc, creating it if absent."""
    if not frappe.db.exists("Website Slideshow", SLIDESHOW_NAME):
        doc = frappe.new_doc("Website Slideshow")
        doc.slideshow_name = SLIDESHOW_NAME
        doc.flags.ignore_permissions = True
        doc.insert()
        frappe.db.commit()
    return frappe.get_doc("Website Slideshow", SLIDESHOW_NAME)


def _append_default_slides(doc):
    """Append the 2 built-in default slides if they are not already present."""
    item_meta = frappe.get_meta("Website Slideshow Item")
    has_item_link = item_meta.has_field("item_link")
    has_image_fit = item_meta.has_field("custom_image_fit")
    has_image_position = item_meta.has_field("custom_image_position")

    existing_images = {(row.image or "").strip() for row in (doc.slideshow_items or [])}
    added = 0
    for default_slide in DEFAULT_HERO_SLIDES:
        if default_slide["image"] in existing_images:
            continue
        row = {
            "image": default_slide["image"],
            "heading": default_slide["title"],
            "description": default_slide["eyebrow"],
            "url": default_slide["subtitle"],
        }
        if has_item_link:
            row["item_link"] = default_slide["link"]
        if has_image_fit:
            row["custom_image_fit"] = default_slide["image_fit"]
        if has_image_position:
            row["custom_image_position"] = default_slide["image_position"]
        doc.append("slideshow_items", row)
        added += 1
    return added


@frappe.whitelist()
def restore_default_slides():
    """Restore any missing built-in default hero slides into CNCLeaders Hero."""
    frappe.only_for(["System Manager", "Website Manager"])
    doc = _get_or_create_slideshow()
    added = _append_default_slides(doc)
    if added:
        doc.flags.ignore_permissions = True
        doc.save()
        if not frappe.flags.in_test:
            frappe.db.commit()
    return {
        "success": True,
        "added": added,
        "message": _("Default slides restored.") if added else _("Default slides are already present."),
    }


def _normalize_buttons(buttons):
    """Normalize a list or JSON string of hero CTA buttons into [{label, url, style}]."""
    if isinstance(buttons, str):
        raw = buttons.strip()
        if not raw:
            return []
        try:
            buttons = json.loads(raw)
        except Exception:
            return []

    if not isinstance(buttons, list):
        return []

    cleaned = []
    for btn in buttons:
        if not isinstance(btn, dict):
            continue
        label = (btn.get("label") or "").strip()
        if not label:
            continue
        url = _safe_url(btn.get("url"))
        style = "secondary" if (btn.get("style") or "").strip().lower() == "secondary" else "primary"
        cleaned.append({"label": label, "url": url, "style": style})
    return cleaned


def _read_slide_buttons(item):
    """Return configured buttons list for a slide row, or None for legacy rows."""
    raw = item.get("custom_buttons")
    if raw is not None and str(raw).strip() != "":
        return _normalize_buttons(raw)
    return None


VALID_IMAGE_FITS = {"cover", "contain"}
VALID_IMAGE_POSITIONS = {"auto", "center", "top", "bottom", "left", "right"}


def _normalize_image_fit(value):
    val = (value or "").strip().lower()
    return val if val in VALID_IMAGE_FITS else "contain"


def _normalize_image_position(value):
    val = (value or "").strip().lower()
    return val if val in VALID_IMAGE_POSITIONS else "auto"


@frappe.whitelist(allow_guest=True)
def get_slides():
    """
    Return the list of hero slides as plain dicts.
    Each dict has: eyebrow, title, subtitle, link, buttons, image, image_fit, image_position, idx.
    """
    if not frappe.db.exists("Website Slideshow", SLIDESHOW_NAME):
        return []

    doc = frappe.get_doc("Website Slideshow", SLIDESHOW_NAME)
    result = []
    for item in sorted(doc.slideshow_items or [], key=lambda x: x.idx):
        buttons = _read_slide_buttons(item)
        fallback_link = buttons[0]["url"] if buttons else _safe_url(item.get("item_link"))
        result.append({
            "name": item.name,
            "idx": item.idx,
            "image": item.image or "",
            "image_fit": _normalize_image_fit(item.get("custom_image_fit")),
            "image_position": _normalize_image_position(item.get("custom_image_position")),
            "title": item.heading or "",
            "eyebrow": item.description or "",
            "subtitle": item.url or "",  # We repurpose the url field as subtitle storage
            "link": fallback_link,
            "buttons": buttons,
        })
    return result


@frappe.whitelist()
def save_slide(
    eyebrow,
    title,
    subtitle,
    link="/catalog",
    image="",
    slide_name=None,
    buttons=None,
    image_fit=None,
    image_position=None,
):
    """
    Insert or update a single hero slide.
    Requires System Manager or Website Manager role.
    """
    frappe.only_for(["System Manager", "Website Manager"])

    doc = _get_or_create_slideshow()
    item_meta = frappe.get_meta("Website Slideshow Item")
    has_custom_buttons = item_meta.has_field("custom_buttons")
    has_item_link = item_meta.has_field("item_link")
    has_image_fit = item_meta.has_field("custom_image_fit")
    has_image_position = item_meta.has_field("custom_image_position")

    clean_fit = _normalize_image_fit(image_fit) if image_fit is not None else None
    clean_pos = _normalize_image_position(image_position) if image_position is not None else None

    _validate_url(link)
    if buttons is not None:
        raw_buttons = buttons
        if isinstance(raw_buttons, str):
            try:
                raw_buttons = json.loads(raw_buttons)
            except Exception:
                raw_buttons = []
        if isinstance(raw_buttons, list):
            for btn in raw_buttons:
                if isinstance(btn, dict):
                    _validate_url(btn.get("url"))

    buttons_json = None
    if buttons is not None:
        buttons_json = json.dumps(_normalize_buttons(buttons), ensure_ascii=False)
        

    saved_row = None
    if slide_name:
        # Update existing slide row
        for item in doc.slideshow_items:
            if item.name == slide_name:
                item.heading = title
                item.description = eyebrow
                item.url = subtitle
                item.image = image
                if has_item_link:
                    item.item_link = link
                if has_custom_buttons and buttons_json is not None:
                    item.custom_buttons = buttons_json
                if has_image_fit and clean_fit is not None:
                    item.custom_image_fit = clean_fit
                if has_image_position and clean_pos is not None:
                    item.custom_image_position = clean_pos
                saved_row = item
                break
    else:
        # Preserve the 2 built-in default slides when the first custom slide is added
        if not doc.slideshow_items:
            _append_default_slides(doc)

        # Append new slide
        new_item = {
            "image": image,
            "heading": title,
            "description": eyebrow,
            "url": subtitle,
        }
        if has_item_link:
            new_item["item_link"] = link
        if has_custom_buttons and buttons_json is not None:
            new_item["custom_buttons"] = buttons_json
        if has_image_fit and clean_fit is not None:
            new_item["custom_image_fit"] = clean_fit
        if has_image_position and clean_pos is not None:
            new_item["custom_image_position"] = clean_pos
        saved_row = doc.append("slideshow_items", new_item)

    doc.flags.ignore_permissions = True
    doc.save()
    if not frappe.flags.in_test:
        frappe.db.commit()
    return {
        "success": True,
        "message": _("Slide saved."),
        "slide_name": saved_row.name if saved_row else slide_name,
    }


@frappe.whitelist()
def delete_slide(slide_name):
    """
    Remove a slide row from the hero slideshow.
    Requires System Manager or Website Manager role.
    """
    frappe.only_for(["System Manager", "Website Manager"])

    doc = _get_or_create_slideshow()
    doc.slideshow_items = [item for item in doc.slideshow_items if item.name != slide_name]
    doc.flags.ignore_permissions = True
    doc.save()
    if not frappe.flags.in_test:
        frappe.db.commit()
    return {"success": True, "message": _("Slide deleted.")}


@frappe.whitelist()
def reorder_slides(slide_names):
    """
    Reorder slides by providing an ordered list of row names.
    Requires System Manager or Website Manager role.
    slide_names: JSON list of row names in desired order.
    """
    frappe.only_for(["System Manager", "Website Manager"])

    if isinstance(slide_names, str):
        slide_names = json.loads(slide_names)

    doc = _get_or_create_slideshow()
    order_map = {name: idx for idx, name in enumerate(slide_names)}

    for item in doc.slideshow_items:
        if item.name in order_map:
            item.idx = order_map[item.name] + 1

    doc.slideshow_items.sort(key=lambda x: x.idx)
    doc.flags.ignore_permissions = True
    doc.save()
    if not frappe.flags.in_test:
        frappe.db.commit()
    return {"success": True, "message": _("Slides reordered.")}


@frappe.whitelist()
def get_image_files(search=None, limit=60):
    """
    Return a list of available public image files from the File DocType.
    Requires slide admin permission.
    """
    if not is_slide_admin():
        frappe.throw(_("Not permitted"), frappe.PermissionError)

    IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".svg", ".gif", ".avif")
    filters = {
        "is_folder": 0,
        "is_private": 0,
    }
    if search:
        filters["file_name"] = ["like", f"%{search}%"]

    files = frappe.get_all(
        "File",
        filters=filters,
        fields=["name", "file_name", "file_url", "creation"],
        order_by="creation desc",
        limit=int(limit) * 2 if limit else 100,
    )

    seen = set()
    result = []
    for f in files:
        url = (f.get("file_url") or "").strip()
        name = (f.get("file_name") or "").strip()
        if not url or url in seen:
            continue
        ext = url.lower().split("?")[0]
        if any(ext.endswith(e) for e in IMAGE_EXTS) or any(name.lower().endswith(e) for e in IMAGE_EXTS):
            seen.add(url)
            result.append({
                "name": f.name,
                "file_name": f.file_name or url.split("/")[-1],
                "file_url": url,
                "creation": str(f.creation),
            })
            if limit and len(result) >= int(limit):
                break

    return result


@frappe.whitelist()
def upload_slide_image(filename=None, file_content=None):
    """
    Upload an image file to be used in slides, stored as a public File record.
    Accepts base64 file_content + filename or standard multipart file from frappe.request.files.
    """
    import base64
    if not is_slide_admin():
        frappe.throw(_("Not permitted"), frappe.PermissionError)

    content = None
    fname = None
    if file_content and filename:
        if "," in file_content:
            file_content = file_content.split(",", 1)[1]
        content = base64.b64decode(file_content)
        fname = filename
    elif hasattr(frappe.request, "files") and "file" in frappe.request.files:
        upload = frappe.request.files["file"]
        fname = upload.filename
        content = upload.read()
    else:
        frappe.throw(_("No file provided for upload."))

    IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".svg", ".gif", ".avif")
    if not any(fname.lower().endswith(e) for e in IMAGE_EXTS):
        frappe.throw(_("Only image files ({0}) are allowed.").format(", ".join(IMAGE_EXTS)))

    file_doc = frappe.get_doc({
        "doctype": "File",
        "file_name": fname,
        "content": content,
        "is_private": 0,
        "attached_to_doctype": "Website Slideshow",
        "attached_to_name": SLIDESHOW_NAME,
    })
    file_doc.flags.ignore_permissions = True
    file_doc.insert()
    frappe.db.commit()

    return {
        "success": True,
        "file_url": file_doc.file_url,
        "file_name": file_doc.file_name,
        "name": file_doc.name,
    }

