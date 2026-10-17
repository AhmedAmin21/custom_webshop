"""
Catalog Filter Manager
======================
Lets a Website / System Manager control the /catalog sidebar filters from the
admin panel without code changes:

  * turn whole filter sections on/off and reorder them
  * turn single values on/off
  * give a value a display label (search still uses the original value)
  * add custom values to the Cutting Tool (tool_family) and Material sections
  * group cutting tools into folders (e.g. "Drilling Tools" -> DR, HV, HB)

Storage: one JSON blob in tabSingles (Webshop Settings /
custom_catalog_filter_config) — same pattern as the tool-family display config,
so no migration is needed. Only overrides are stored; on read the config is
merged with the values discovered live (static lists, brands, ERP attributes).
Anything not in the saved config is shown with its original label.
"""

import json
import re

import frappe
from frappe.utils import cstr

from custom_webshop.api.item_parser import ALL_TOOL_FAMILIES, MATERIAL_LABELS

_SINGLES_DOCTYPE = "Webshop Settings"
_CONFIG_FIELD = "custom_catalog_filter_config"
PUBLIC_CACHE_KEY = "custom_webshop:catalog_filters"

ADMIN_ROLES = ["System Manager", "Website Manager"]
BRAND_ATTRIBUTE = "Brand - الماركة"

FIXED_SECTION_KEYS = ("tool_family", "material", "brand")
CUSTOM_VALUE_SECTIONS = ("tool_family", "material")
ATTR_PREFIX = "attr:"

MAX_VALUE_LEN = 40
MAX_LABEL_LEN = 80

# Values are comma-joined in requests/URLs and used inside SQL LIKE patterns.
_INVALID_VALUE_CHARS = re.compile(r"[,%_]")
_FOLDER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")


# ---------------------------------------------------------------------------
# Raw config storage
# ---------------------------------------------------------------------------

def _read_config():
	"""Return the saved config dict ({"sections": [...]}) — empty when absent/corrupt."""
	rows = frappe.db.sql(
		"SELECT `value` FROM `tabSingles` WHERE `doctype`=%s AND `field`=%s",
		(_SINGLES_DOCTYPE, _CONFIG_FIELD),
	)
	if not rows or not rows[0][0]:
		return {"sections": []}
	try:
		data = json.loads(rows[0][0])
	except Exception:
		return {"sections": []}
	if not isinstance(data, dict) or not isinstance(data.get("sections"), list):
		return {"sections": []}
	return data


def _write_config(config):
	value = json.dumps(config, ensure_ascii=False)
	if frappe.db.sql(
		"SELECT 1 FROM `tabSingles` WHERE `doctype`=%s AND `field`=%s",
		(_SINGLES_DOCTYPE, _CONFIG_FIELD),
	):
		frappe.db.sql(
			"UPDATE `tabSingles` SET `value`=%s WHERE `doctype`=%s AND `field`=%s",
			(value, _SINGLES_DOCTYPE, _CONFIG_FIELD),
		)
	else:
		frappe.db.sql(
			"INSERT INTO `tabSingles` (`doctype`, `field`, `value`) VALUES (%s, %s, %s)",
			(_SINGLES_DOCTYPE, _CONFIG_FIELD, value),
		)
	frappe.db.commit()


def clear_filter_cache():
	frappe.cache().delete_value(PUBLIC_CACHE_KEY)


def clear_filter_cache_hook(doc=None, method=None):
	"""doc_events entry point (Item Attribute on_update / on_trash)."""
	clear_filter_cache()


def get_custom_values(section_key):
	"""
	Return the admin-added custom values of a section as [{"value", "label"}].
	Cheap (no discovery queries) — used by catalog.get_all_tool_families /
	get_all_materials so custom values reach the home page tab too.
	"""
	for section in _read_config()["sections"]:
		if isinstance(section, dict) and section.get("key") == section_key:
			return [
				{"value": v["value"], "label": cstr(v.get("label"))}
				for v in section.get("values") or []
				if isinstance(v, dict) and v.get("custom") and v.get("value")
			]
	return []


# ---------------------------------------------------------------------------
# Discovery — what the catalog can filter on right now
# ---------------------------------------------------------------------------

def is_brand_attribute(name):
	lower = cstr(name).lower()
	return lower == BRAND_ATTRIBUTE.lower() or lower == "brand" or "الماركة" in lower


def _discover_sections():
	"""Default sections in default order, each with its natural list of values."""
	from custom_webshop.api.catalog import get_brands, get_item_attributes

	sections = [
		{"key": "tool_family", "type": "tool_family", "name": "Cutting Tool",
		 "values": list(ALL_TOOL_FAMILIES)},
		{"key": "material", "type": "material", "name": "Material",
		 "values": list(MATERIAL_LABELS.keys())},
		{"key": "brand", "type": "brand", "name": "Brand", "attribute": BRAND_ATTRIBUTE,
		 "values": [r["brand"] for r in (get_brands() or []) if r.get("brand")]},
	]
	for attr in get_item_attributes() or []:
		name = attr.get("attribute")
		if not name or is_brand_attribute(name):
			continue
		sections.append({
			"key": f"{ATTR_PREFIX}{name}", "type": "attribute", "name": name,
			"attribute": name, "values": list(attr.get("values") or []),
		})
	return sections


# ---------------------------------------------------------------------------
# Merge saved overrides with discovered values
# ---------------------------------------------------------------------------

def merge_config(config, discovered):
	"""
	Return the full section list (admin view): every discovered section/value,
	plus custom values, with saved overrides applied. Pure function (testable).
	"""
	saved = {}
	for s in config.get("sections") or []:
		if isinstance(s, dict) and s.get("key") and s["key"] not in saved:
			saved[s["key"]] = s

	disc_map = {d["key"]: d for d in discovered}
	order = [k for k in saved if k in disc_map]
	order += [d["key"] for d in discovered if d["key"] not in saved]

	result = []
	for key in order:
		d = disc_map[key]
		s = saved.get(key, {})
		saved_vals = {}
		for v in s.get("values") or []:
			if isinstance(v, dict) and v.get("value") and v["value"] not in saved_vals:
				saved_vals[v["value"]] = v

		values, seen = [], set()
		for raw in d["values"]:
			value = cstr(raw)
			if not value or value in seen:
				continue
			seen.add(value)
			o = saved_vals.get(value, {})
			search_val = cstr(o.get("search_value") or o.get("value")).strip() or value
			values.append({
				"value": value,
				"search_value": search_val,
				"label": cstr(o.get("label")),
				"enabled": bool(o.get("enabled", True)),
				"custom": False,
			})

		if key in CUSTOM_VALUE_SECTIONS:
			for value, o in saved_vals.items():
				if o.get("custom") and value not in seen:
					seen.add(value)
					search_val = cstr(o.get("search_value") or o.get("value")).strip() or value
					values.append({
						"value": value,
						"search_value": search_val,
						"label": cstr(o.get("label")),
						"enabled": bool(o.get("enabled", True)),
						"custom": True,
					})

		section = {
			"key": key,
			"type": d["type"],
			"name": d["name"],
			"attribute": d.get("attribute"),
			"enabled": bool(s.get("enabled", True)),
			"title": cstr(s.get("title")),
			"values": values,
		}

		if key == "tool_family":
			folders, assigned = [], set()
			for f in s.get("folders") or []:
				if not isinstance(f, dict) or not f.get("id"):
					continue
				members = []
				for v in f.get("values") or []:
					if v in seen and v not in assigned:
						assigned.add(v)
						members.append(v)
				folders.append({
					"id": f["id"],
					"label": cstr(f.get("label")),
					"enabled": bool(f.get("enabled", True)),
					"values": members,
				})
			section["folders"] = folders

		result.append(section)
	return result


def build_public_sections(merged):
	"""
	Reduce the merged view to what the storefront renders: enabled sections
	and values only; values that live in an enabled folder are moved into it.
	"""
	out = []
	for s in merged:
		if not s["enabled"]:
			continue
		enabled_vals = [v for v in s["values"] if v["enabled"]]
		by_value = {v["value"]: v for v in enabled_vals}

		folders, in_folder = [], set()
		for f in s.get("folders") or []:
			if not f["enabled"]:
				continue
			members = [by_value[v] for v in f["values"] if v in by_value]
			if not members:
				continue
			in_folder.update(m["value"] for m in members)
			folders.append({
				"id": f["id"],
				"label": f["label"],
				"values": [
					{"value": m.get("search_value") or m["value"], "label": m["label"]}
					for m in members
				],
			})

		top = [
			{"value": v.get("search_value") or v["value"], "label": v["label"]}
			for v in enabled_vals if v["value"] not in in_folder
		]
		if not top and not folders:
			continue

		out.append({
			"key": s["key"],
			"type": s["type"],
			"attribute": s.get("attribute"),
			"title": s["title"],
			"values": top,
			"folders": folders,
		})
	return out


# ---------------------------------------------------------------------------
# Validation / normalisation of what the admin saves
# ---------------------------------------------------------------------------

def _clean_label(value, what="Label"):
	label = re.sub(r"\s+", " ", cstr(value)).strip()
	if len(label) > MAX_LABEL_LEN:
		frappe.throw(f"{what} '{label[:20]}…' is longer than {MAX_LABEL_LEN} characters.")
	return label


def _valid_section_key(key):
	return key in FIXED_SECTION_KEYS or (key.startswith(ATTR_PREFIX) and len(key) > len(ATTR_PREFIX))


def normalize_config(sections):
	"""
	Validate the admin payload (list of sections) and return the compact config
	to store. Overrides (search_value, label, disabled, custom) are kept.
	Raises frappe.ValidationError on invalid inputs.
	"""
	if not isinstance(sections, list):
		frappe.throw("Filter settings must be a list of sections.")

	out, seen_keys = [], set()
	for s in sections:
		if not isinstance(s, dict):
			continue
		key = cstr(s.get("key")).strip()
		if not key or key in seen_keys or not _valid_section_key(key):
			continue
		seen_keys.add(key)
		allow_custom = key in CUSTOM_VALUE_SECTIONS

		values, seen_vals = [], set()
		for v in s.get("values") or []:
			if not isinstance(v, dict):
				continue
			custom = bool(v.get("custom")) and allow_custom
			value = cstr(v.get("value")).strip()
			search_val = cstr(v.get("search_value")).strip() or value
			if key in ("tool_family", "material") and search_val:
				search_val = search_val.upper()

			if custom:
				value = value.upper()
				if not value:
					frappe.throw("Every custom value needs a search value.")
				search_val = value

			if not value:
				continue

			if search_val:
				if len(search_val) > MAX_VALUE_LEN:
					frappe.throw(f"Search value '{search_val[:20]}…' is longer than {MAX_VALUE_LEN} characters.")
				if _INVALID_VALUE_CHARS.search(search_val):
					frappe.throw(f"Search value '{search_val}' must not contain , % or _ characters.")

			if value in seen_vals:
				if custom:
					frappe.throw(f"Value '{value}' is listed more than once.")
				continue
			seen_vals.add(value)

			label = _clean_label(v.get("label"))
			enabled = bool(v.get("enabled", True))
			has_override = (
				custom or
				label or
				not enabled or
				(search_val and search_val != value)
			)
			if has_override:
				entry = {
					"value": value,
					"label": label,
					"enabled": enabled,
					"custom": custom,
				}
				if search_val and search_val != value:
					entry["search_value"] = search_val
				values.append(entry)

		section = {
			"key": key,
			"enabled": bool(s.get("enabled", True)),
			"title": _clean_label(s.get("title"), "Section title"),
			"values": values,
		}

		if key == "tool_family":
			folders, assigned, folder_ids = [], {}, set()
			for f in s.get("folders") or []:
				if not isinstance(f, dict):
					continue
				label = _clean_label(f.get("label"), "Folder name")
				if not label:
					frappe.throw("Every folder needs a name.")
				fid = cstr(f.get("id")).strip()
				if not _FOLDER_ID_RE.match(fid) or fid in folder_ids:
					fid = "f_" + frappe.generate_hash(length=8)
				folder_ids.add(fid)
				members = []
				for raw in f.get("values") or []:
					val = cstr(raw).strip()
					if not val or val in members:
						continue
					if val in assigned:
						frappe.throw(f"'{val}' is in two folders ('{assigned[val]}' and '{label}'). A tool can be in one folder only.")
					assigned[val] = label
					members.append(val)
				folders.append({"id": fid, "label": label, "enabled": bool(f.get("enabled", True)), "values": members})
			section["folders"] = folders

		out.append(section)
	return {"sections": out}


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

def _generate_public_filters():
	return build_public_sections(merge_config(_read_config(), _discover_sections()))


@frappe.whitelist(allow_guest=True)
def get_catalog_filters():
	"""Storefront: ordered, enabled filter sections with labels and folders."""
	return frappe.cache().get_value(PUBLIC_CACHE_KEY, generator=_generate_public_filters)


@frappe.whitelist()
def get_catalog_filter_admin_config():
	"""Admin: every section/value (incl. disabled) with current overrides."""
	frappe.only_for(ADMIN_ROLES)
	return merge_config(_read_config(), _discover_sections())


@frappe.whitelist(methods=["POST"])
def save_catalog_filter_config(sections):
	"""Admin: validate and store the filter settings, then refresh caches."""
	frappe.only_for(ADMIN_ROLES)
	if isinstance(sections, str):
		try:
			sections = json.loads(sections)
		except ValueError:
			frappe.throw("Invalid filter settings.")
	config = normalize_config(sections)
	_write_config(config)
	clear_filter_cache()
	return {"success": True}
