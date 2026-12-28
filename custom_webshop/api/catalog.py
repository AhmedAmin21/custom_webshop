import json
import math

import frappe

from custom_webshop.api.item_parser import (
	ALL_TOOL_FAMILIES,
	MATERIAL_LABELS,
	build_material_like_pattern,
	build_tool_family_like_pattern,
	get_material_label,
	parse_item_name,
)


def clear_catalog_caches(doc=None, method=None):
	from custom_webshop.api.catalog_filters import clear_filter_cache

	frappe.cache().delete_value("custom_webshop:tool_families")
	frappe.cache().delete_value("custom_webshop:materials")
	frappe.cache().delete_value("custom_webshop:item_attributes")
	clear_filter_cache()


@frappe.whitelist(allow_guest=True)
def get_full_product_page_data(item_name):
	from webshop.webshop.api import get_product_filter_data
	from webshop.webshop.shopping_cart.product_info import get_product_info_for_website
	
	# 1. Fetch item by route or code
	args = json.dumps({"field_filters": {"route": [item_name]}, "start": 0})
	data = get_product_filter_data(query_args=args)
	items = data.get("items", [])
	
	if not items:
		args = json.dumps({"field_filters": {"item_code": [item_name]}, "start": 0})
		data = get_product_filter_data(query_args=args)
		items = data.get("items", [])
		
	if not items:
		return {"error": "Not found"}
		
	item = items[0]
	item_code = item.get("item_code") or item.get("name")
	
	# 2. Fetch product info (price, stock)
	info = get_product_info_for_website(item_code=item_code, skip_quotation_creation=True) or {}

	# Always compute real stock across all warehouses from tabBin so items whose
	# Website Item has no `website_warehouse` set aren't falsely marked out of stock.
	_attach_stock_status([item])
	p_info = info.setdefault("product_info", {})
	p_info["stock_qty"] = item.get("stock_qty", 0)
	p_info["in_stock"] = 1 if item.get("in_stock") else 0

	# Ensure price in product_info and item is always the latest Item Price
	price_list = frappe.db.get_single_value("Webshop Settings", "price_list")
	if price_list and item_code:
		latest_prices = frappe.get_all(
			"Item Price",
			fields=["price_list_rate", "currency"],
			filters={"price_list": price_list, "item_code": item_code, "selling": 1},
			order_by="valid_from DESC, modified DESC",
			limit=1,
		)
		if not latest_prices:
			template_code = frappe.db.get_value("Item", item_code, "variant_of")
			if template_code:
				latest_prices = frappe.get_all(
					"Item Price",
					fields=["price_list_rate", "currency"],
					filters={"price_list": price_list, "item_code": template_code, "selling": 1},
					order_by="valid_from DESC, modified DESC",
					limit=1,
				)
		if latest_prices:
			lp = latest_prices[0]
			currency = lp.currency or frappe.db.get_value("Price List", price_list, "currency")
			formatted_rate = frappe.utils.fmt_money(lp.price_list_rate, currency=currency)
			p_info = info.setdefault("product_info", {})
			p_price = p_info.setdefault("price", {})
			p_price["price_list_rate"] = lp.price_list_rate
			p_price["currency"] = currency
			p_price["formatted_price"] = formatted_rate
			item["price"] = lp.price_list_rate
			item["price_list_rate"] = lp.price_list_rate
			item["formatted_price"] = formatted_rate
	
	# 3. Fetch item master details
	master = get_item_master_details(item_code) or {}
	if master.get("description"):
		item["description"] = master["description"]
	if master.get("image"):
		item["image"] = master["image"]
		
	# 4. Fetch specifications from variant attributes
	specs = get_item_variant_specifications(item_code)

	return {
		"item": item,
		"product_info": info,
		"specifications": specs
	}


@frappe.whitelist(allow_guest=True)
def get_item_variant_specifications(item_code, web_item=None):
	"""
	Return list of specifications for item_code derived from tabItem Variant Attribute,
	filtered, ordered, and labeled according to admin configuration.
	Each entry: {"attribute": "Flute", "label": "Flute", "value": "4", "description": "4"}
	"""
	if not item_code:
		return []

	# 1. Fetch raw variant attributes from DB
	attrs = frappe.db.sql(
		"""
		SELECT 
			attribute,
			attribute_value AS value
		FROM `tabItem Variant Attribute`
		WHERE parent = %s 
		  AND attribute_value IS NOT NULL 
		  AND attribute_value != ''
		ORDER BY idx ASC, attribute ASC
		""",
		(item_code,),
		as_dict=True,
	)

	if not attrs:
		variant_of = frappe.db.get_value("Item", item_code, "variant_of")
		if variant_of:
			attrs = frappe.db.sql(
				"""
				SELECT 
					attribute,
					attribute_value AS value
				FROM `tabItem Variant Attribute`
				WHERE parent = %s 
				  AND attribute_value IS NOT NULL 
				  AND attribute_value != ''
				ORDER BY idx ASC, attribute ASC
				""",
				(variant_of,),
				as_dict=True,
			)

	raw_map = {}
	for a in attrs:
		attr_name = (a.get("attribute") or "").strip()
		val = (a.get("value") or "").strip()
		if attr_name and val and attr_name not in raw_map:
			raw_map[attr_name] = val

	# 2. Check admin specifications configuration
	raw_config = _read_display_product_specs_config()
	specs = []
	seen = set()

	config_list = None
	if raw_config:
		try:
			parsed = json.loads(raw_config)
			if isinstance(parsed, list):
				config_list = parsed
		except Exception:
			config_list = None

	if config_list is not None:
		cfg_lookup = {}
		order_keys = []
		for item in config_list:
			if isinstance(item, dict) and "attribute" in item:
				name = str(item["attribute"]).strip()
				cfg_lookup[name.lower()] = {
					"enabled": bool(item.get("enabled", True)),
					"label": str(item.get("label", "") or "").strip(),
					"original_name": name,
				}
				order_keys.append(name.lower())
			elif isinstance(item, str):
				name = item.strip()
				cfg_lookup[name.lower()] = {"enabled": True, "label": "", "original_name": name}
				order_keys.append(name.lower())

		# Process configured attributes in saved order
		for k in order_keys:
			cfg = cfg_lookup[k]
			if not cfg["enabled"]:
				continue
			matching_raw_key = next((rk for rk in raw_map if rk.lower() == k), None)
			if matching_raw_key:
				val = raw_map[matching_raw_key]
				disp_label = cfg["label"] or matching_raw_key
				specs.append({
					"attribute": matching_raw_key,
					"label": disp_label,
					"value": val,
					"description": val
				})
				seen.add(matching_raw_key.lower())

		# Any remaining raw attributes not explicitly configured: include at end if not disabled
		for rk, val in raw_map.items():
			if rk.lower() not in seen:
				cfg = cfg_lookup.get(rk.lower())
				if cfg and not cfg["enabled"]:
					continue
				disp_label = (cfg and cfg["label"]) or rk
				specs.append({
					"attribute": rk,
					"label": disp_label,
					"value": val,
					"description": val
				})
				seen.add(rk.lower())
	else:
		# No config saved yet: default order from DB
		for rk, val in raw_map.items():
			specs.append({
				"attribute": rk,
				"label": rk,
				"value": val,
				"description": val
			})
			seen.add(rk.lower())

	# 3. Merge website_specifications if provided
	if web_item:
		for row in web_item.get("website_specifications", []):
			lbl = (row.label or "").strip()
			desc = (row.description or "").strip()
			if lbl and desc and lbl.lower() not in seen:
				seen.add(lbl.lower())
				specs.append({
					"attribute": lbl,
					"label": lbl,
					"value": desc,
					"description": desc
				})

	return specs


@frappe.whitelist(allow_guest=True)
def get_item_master_details(item_code):
	"""Return image and description directly from Item master for a given item_code."""
	if not item_code:
		return {}
	return frappe.db.get_value(
		"Item",
		item_code,
		["name", "item_code", "item_name", "image", "description"],
		as_dict=True,
	) or {}


@frappe.whitelist(allow_guest=True)
def get_brands():
	"""Return brand names from the 'Brand - الماركة' Item Attribute values."""
	brand_attr = frappe.db.get_value(
		"Item Attribute",
		{"name": ["like", "%Brand%"]},
		"name",
	) or "Brand - الماركة"

	rows = frappe.db.sql(
		"""
		SELECT 
			iav.attribute_value AS brand,
			iav.abbr AS abbr,
			iav.parent AS attribute
		FROM `tabItem Attribute Value` iav
		WHERE iav.parent = %s
		ORDER BY iav.idx ASC, iav.attribute_value ASC
		""",
		[brand_attr],
		as_dict=True,
	)

	if not rows:
		rows = frappe.db.sql(
			"""
			SELECT 
				iav.attribute_value AS brand,
				iav.abbr AS abbr,
				iav.parent AS attribute
			FROM `tabItem Attribute Value` iav
			WHERE iav.parent LIKE %s
			ORDER BY iav.idx ASC, iav.attribute_value ASC
			""",
			["%Brand%"],
			as_dict=True,
		)

	return rows


def _generate_item_attributes():
	rows = frappe.db.sql(
		"""
		SELECT DISTINCT iva.attribute, iva.attribute_value
		FROM `tabItem Variant Attribute` iva
		INNER JOIN `tabWebsite Item` wi ON wi.item_code = iva.parent
		WHERE wi.published = 1
		  AND iva.attribute_value IS NOT NULL
		  AND iva.attribute_value != ''
		ORDER BY iva.attribute, iva.attribute_value
		""",
		as_dict=True,
	)

	# Group into { attribute_name: [value, ...] }
	grouped = {}
	for row in rows:
		attr = row["attribute"]
		if attr not in grouped:
			grouped[attr] = []
		grouped[attr].append(row["attribute_value"])

	return [{"attribute": k, "values": v} for k, v in grouped.items()]


@frappe.whitelist(allow_guest=True)
def get_item_attributes():
	"""
	Return all Item Attributes with the distinct values actually used on
	published Website Items, grouped so callers get one entry per
	(attribute, attribute_value) pair.
	"""
	return frappe.cache().get_value(
		"custom_webshop:item_attributes",
		generator=_generate_item_attributes
	)


_SINGLES_DOCTYPE = "Webshop Settings"
_SINGLES_FIELD = "custom_display_attributes"


def _read_display_attribute_config():
	"""Read the raw JSON config from the Singles table, returns None if absent."""
	rows = frappe.db.sql(
		"SELECT `value` FROM `tabSingles` WHERE `doctype`=%s AND `field`=%s",
		(_SINGLES_DOCTYPE, _SINGLES_FIELD),
	)
	if rows and rows[0][0]:
		return rows[0][0]
	return None


def _write_display_attribute_config(value_json):
	"""Upsert the JSON config directly into the Singles table."""
	existing = frappe.db.sql(
		"SELECT `value` FROM `tabSingles` WHERE `doctype`=%s AND `field`=%s",
		(_SINGLES_DOCTYPE, _SINGLES_FIELD),
	)
	if existing:
		frappe.db.sql(
			"UPDATE `tabSingles` SET `value`=%s WHERE `doctype`=%s AND `field`=%s",
			(value_json, _SINGLES_DOCTYPE, _SINGLES_FIELD),
		)
	else:
		frappe.db.sql(
			"INSERT INTO `tabSingles` (`doctype`, `field`, `value`) VALUES (%s, %s, %s)",
			(_SINGLES_DOCTYPE, _SINGLES_FIELD, value_json),
		)
	frappe.db.commit()


@frappe.whitelist(allow_guest=True)
def get_display_attributes():
	"""
	Return attributes for shop page carousels, filtered and ordered by the
	admin config stored in the Singles table.

	If no config is set, falls back to the full get_item_attributes() list.
	"""
	all_attrs = get_item_attributes()

	raw = _read_display_attribute_config()
	if not raw:
		return all_attrs
	try:
		selected = json.loads(raw)
		if not isinstance(selected, list):
			return all_attrs
	except Exception:
		return all_attrs

	# Build a lookup for fast access
	attr_map = {a["attribute"]: a for a in all_attrs}

	# Return only selected attributes in their configured order
	result = []
	for name in selected:
		if name in attr_map:
			result.append(attr_map[name])
	return result


@frappe.whitelist()
def save_display_attributes(attribute_names):
	"""
	Persist the ordered list of enabled attribute names.
	Requires System Manager or Website Manager role.
	attribute_names: JSON list of attribute name strings.
	"""
	frappe.only_for(["System Manager", "Website Manager"])

	if isinstance(attribute_names, str):
		attribute_names = json.loads(attribute_names)

	if not isinstance(attribute_names, list):
		frappe.throw("attribute_names must be a list")

	_write_display_attribute_config(json.dumps(attribute_names))
	return {"success": True}


# ============================================================================
# Tool Family & Material — derived from Item Name (no DB schema changes)
# ============================================================================

_TF_SINGLES_FIELD = "custom_display_tool_families"
_BRAND_SINGLES_FIELD = "custom_display_brands"
_SPECS_SINGLES_FIELD = "custom_display_product_specs"


def _read_display_tool_family_config():
	"""Read saved tool-family display order from Singles, returns None if absent."""
	rows = frappe.db.sql(
		"SELECT `value` FROM `tabSingles` WHERE `doctype`=%s AND `field`=%s",
		(_SINGLES_DOCTYPE, _TF_SINGLES_FIELD),
	)
	if rows and rows[0][0]:
		return rows[0][0]
	return None


def _write_display_tool_family_config(value_json):
	"""Upsert the tool-family display config directly into the Singles table."""
	existing = frappe.db.sql(
		"SELECT `value` FROM `tabSingles` WHERE `doctype`=%s AND `field`=%s",
		(_SINGLES_DOCTYPE, _TF_SINGLES_FIELD),
	)
	if existing:
		frappe.db.sql(
			"UPDATE `tabSingles` SET `value`=%s WHERE `doctype`=%s AND `field`=%s",
			(value_json, _SINGLES_DOCTYPE, _TF_SINGLES_FIELD),
		)
	else:
		frappe.db.sql(
			"INSERT INTO `tabSingles` (`doctype`, `field`, `value`) VALUES (%s, %s, %s)",
			(_SINGLES_DOCTYPE, _TF_SINGLES_FIELD, value_json),
		)
	frappe.db.commit()


def _read_display_brands_config():
	"""Read saved brand display order from Singles, returns None if absent."""
	rows = frappe.db.sql(
		"SELECT `value` FROM `tabSingles` WHERE `doctype`=%s AND `field`=%s",
		(_SINGLES_DOCTYPE, _BRAND_SINGLES_FIELD),
	)
	if rows and rows[0][0]:
		return rows[0][0]
	return None


def _write_display_brands_config(value_json):
	"""Upsert the brand display config directly into the Singles table."""
	existing = frappe.db.sql(
		"SELECT `value` FROM `tabSingles` WHERE `doctype`=%s AND `field`=%s",
		(_SINGLES_DOCTYPE, _BRAND_SINGLES_FIELD),
	)
	if existing:
		frappe.db.sql(
			"UPDATE `tabSingles` SET `value`=%s WHERE `doctype`=%s AND `field`=%s",
			(value_json, _SINGLES_DOCTYPE, _BRAND_SINGLES_FIELD),
		)
	else:
		frappe.db.sql(
			"INSERT INTO `tabSingles` (`doctype`, `field`, `value`) VALUES (%s, %s, %s)",
			(_SINGLES_DOCTYPE, _BRAND_SINGLES_FIELD, value_json),
		)
	frappe.db.commit()


def _read_display_product_specs_config():
	"""Read saved product specs display config from Singles, returns None if absent."""
	rows = frappe.db.sql(
		"SELECT `value` FROM `tabSingles` WHERE `doctype`=%s AND `field`=%s",
		(_SINGLES_DOCTYPE, _SPECS_SINGLES_FIELD),
	)
	if rows and rows[0][0]:
		return rows[0][0]
	return None


def _write_display_product_specs_config(value_json):
	"""Upsert the product specs display config directly into the Singles table."""
	existing = frappe.db.sql(
		"SELECT `value` FROM `tabSingles` WHERE `doctype`=%s AND `field`=%s",
		(_SINGLES_DOCTYPE, _SPECS_SINGLES_FIELD),
	)
	if existing:
		frappe.db.sql(
			"UPDATE `tabSingles` SET `value`=%s WHERE `doctype`=%s AND `field`=%s",
			(value_json, _SINGLES_DOCTYPE, _SPECS_SINGLES_FIELD),
		)
	else:
		frappe.db.sql(
			"INSERT INTO `tabSingles` (`doctype`, `field`, `value`) VALUES (%s, %s, %s)",
			(_SINGLES_DOCTYPE, _SPECS_SINGLES_FIELD, value_json),
		)
	frappe.db.commit()


def _get_published_item_names():
	"""Return item_name values for all published Website Items that have one."""
	rows = frappe.db.sql(
		"""
		SELECT i.item_name
		FROM `tabWebsite Item` wi
		INNER JOIN `tabItem` i ON i.name = wi.item_code
		WHERE wi.published = 1
		  AND i.item_name IS NOT NULL
		  AND i.item_name != ''
		""",
		as_list=True,
	)
	return [r[0] for r in rows]


def _generate_tool_families():
	seen = set()
	result = []
	for name in _get_published_item_names():
		parsed = parse_item_name(name)
		if parsed and parsed["tool_family"] and parsed["tool_family"] not in seen:
			seen.add(parsed["tool_family"])
			result.append({"tool_family": parsed["tool_family"]})
	result.sort(key=lambda x: x["tool_family"])
	return result


@frappe.whitelist(allow_guest=True)
def get_tool_families():
	"""
	Return distinct Tool Families derived from published item names, sorted.
	Each entry: {"tool_family": "SEM"}
	"""
	return frappe.cache().get_value(
		"custom_webshop:tool_families",
		generator=_generate_tool_families
	)


def _generate_materials():
	seen = set()
	result = []
	for name in _get_published_item_names():
		parsed = parse_item_name(name)
		if parsed and parsed["material"] and parsed["material"] not in seen:
			seen.add(parsed["material"])
			labels = MATERIAL_LABELS.get(parsed["material"], {})
			result.append({
				"material": parsed["material"],
				"label_en": labels.get("en", parsed["material"]),
				"label_ar": labels.get("ar", parsed["material"]),
			})
	result.sort(key=lambda x: x["material"])
	return result


@frappe.whitelist(allow_guest=True)
def get_materials():
	"""
	Return distinct Materials derived from published item names, sorted.
	Each entry: {"material": "C", "label_en": "Carbide", "label_ar": "كربيد"}
	"""
	return frappe.cache().get_value(
		"custom_webshop:materials",
		generator=_generate_materials
	)


@frappe.whitelist(allow_guest=True)
def get_all_tool_families():
	"""
	Return the full canonical list of known tool families: the static config
	plus custom tool families added in the admin Catalog Filters tab.
	"""
	from custom_webshop.api.catalog_filters import get_custom_values

	result = [{"tool_family": tf, "description": ""} for tf in ALL_TOOL_FAMILIES]
	known = set(ALL_TOOL_FAMILIES)
	for custom in get_custom_values("tool_family"):
		if custom["value"] not in known:
			known.add(custom["value"])
			result.append({"tool_family": custom["value"], "description": ""})
	return result


@frappe.whitelist(allow_guest=True)
def get_all_materials():
	"""
	Return the full canonical list of known materials: the static config plus
	custom materials added in the admin Catalog Filters tab.
	"""
	from custom_webshop.api.catalog_filters import get_custom_values

	result = [
		{"material": code, "label_en": labels["en"], "label_ar": labels["ar"]}
		for code, labels in MATERIAL_LABELS.items()
	]
	for custom in get_custom_values("material"):
		if custom["value"] not in MATERIAL_LABELS:
			label = custom["label"] or custom["value"]
			result.append({"material": custom["value"], "label_en": label, "label_ar": label})
	return result


@frappe.whitelist(allow_guest=True)
def get_display_tool_families():
	"""
	Return tool families for the home page carousels, filtered and ordered by
	the admin config stored in Singles.

	Uses the static canonical list as source of truth so saved selections work
	even before matching products exist in the DB.

	Falls back to the full static list when no config is set.
	"""
	# Static list is source of truth — not DB-derived
	all_families = get_all_tool_families()

	raw = _read_display_tool_family_config()
	if not raw:
		return all_families
	try:
		selected = json.loads(raw)
		if not isinstance(selected, list):
			return all_families
	except Exception:
		return all_families

	family_map = {f["tool_family"]: f for f in all_families}
	result = []
	for item in selected:
		if isinstance(item, str):
			tf_name = item
			desc = ""
		elif isinstance(item, dict):
			tf_name = item.get("tool_family")
			desc = item.get("description", "") or ""
		else:
			continue
		if tf_name in family_map:
			result.append({"tool_family": tf_name, "description": desc})
	return result


@frappe.whitelist()
def save_display_tool_families(tool_family_names):
	"""
	Persist the ordered list of enabled tool family names and optional descriptions.
	Requires System Manager or Website Manager role.
	tool_family_names: JSON list of tool family names (strings) or dicts with {tool_family, description}.
	"""
	frappe.only_for(["System Manager", "Website Manager"])

	if isinstance(tool_family_names, str):
		tool_family_names = json.loads(tool_family_names)

	if not isinstance(tool_family_names, list):
		frappe.throw("tool_family_names must be a list")

	cleaned = []
	for item in tool_family_names:
		if isinstance(item, str):
			cleaned.append({"tool_family": item, "description": ""})
		elif isinstance(item, dict) and "tool_family" in item:
			cleaned.append({
				"tool_family": str(item["tool_family"]),
				"description": str(item.get("description", "") or "")
			})

	_write_display_tool_family_config(json.dumps(cleaned))
	return {"success": True}


@frappe.whitelist(allow_guest=True)
def get_all_brands():
	"""
	Return the full list of all known brands: existing Item Attribute values
	plus any custom brands configured in catalog filters.
	Each entry: {"brand": "...", "description": "", "abbr": "...", "attribute": "..."}
	"""
	from custom_webshop.api.catalog_filters import get_custom_values

	raw_brands = get_brands() or []
	seen = set()
	result = []
	for b in raw_brands:
		name = b.get("brand")
		if name and name not in seen:
			seen.add(name)
			result.append({
				"brand": name,
				"description": "",
				"abbr": b.get("abbr", ""),
				"attribute": b.get("attribute", "Brand - الماركة"),
			})

	for custom in get_custom_values("brand"):
		val = custom.get("value")
		if val and val not in seen:
			seen.add(val)
			result.append({
				"brand": val,
				"description": "",
				"abbr": val,
				"attribute": "Brand - الماركة",
			})

	return result


@frappe.whitelist(allow_guest=True)
def get_display_brands():
	"""
	Return brands for the home page marquee, filtered and ordered by the admin config stored in Singles.
	Falls back to all brands when no config is set.
	"""
	all_brands = get_all_brands()

	raw = _read_display_brands_config()
	if raw is None:
		return all_brands
	try:
		selected = json.loads(raw)
		if not isinstance(selected, list):
			return all_brands
	except Exception:
		return all_brands

	brand_map = {b["brand"]: b for b in all_brands}
	result = []
	for item in selected:
		if isinstance(item, str):
			brand_name = item
			desc = ""
		elif isinstance(item, dict):
			brand_name = item.get("brand")
			desc = item.get("description", "") or ""
		else:
			continue
		if brand_name in brand_map:
			entry = dict(brand_map[brand_name])
			entry["description"] = desc
			result.append(entry)
	return result


@frappe.whitelist()
def save_display_brands(brand_names):
	"""
	Persist the ordered list of enabled brand names and optional descriptions.
	Requires System Manager or Website Manager role.
	brand_names: JSON list of brand names (strings) or dicts with {brand, description}.
	"""
	frappe.only_for(["System Manager", "Website Manager"])

	if isinstance(brand_names, str):
		brand_names = json.loads(brand_names)

	if not isinstance(brand_names, list):
		frappe.throw("brand_names must be a list")

	cleaned = []
	for item in brand_names:
		if isinstance(item, str):
			cleaned.append({"brand": item, "description": ""})
		elif isinstance(item, dict) and "brand" in item:
			cleaned.append({
				"brand": str(item["brand"]),
				"description": str(item.get("description", "") or "")
			})

	_write_display_brands_config(json.dumps(cleaned))
	return {"success": True}


@frappe.whitelist(allow_guest=True)
def get_all_specification_attributes():
	"""
	Return all known item attributes that can appear in product specifications.
	Returns list of dicts: [{"attribute": "Flute", "label": "Flute"}, ...]
	"""
	attr_names = frappe.db.sql(
		"""
		SELECT name FROM `tabItem Attribute`
		UNION
		SELECT DISTINCT attribute as name FROM `tabItem Variant Attribute` WHERE attribute IS NOT NULL AND attribute != ''
		ORDER BY name ASC
		""",
		as_dict=True,
	)
	result = []
	seen = set()
	for row in attr_names:
		name = row.get("name")
		if name and name not in seen:
			seen.add(name)
			result.append({"attribute": name, "label": name})
	return result


@frappe.whitelist(allow_guest=True)
def get_display_product_specs_config():
	"""
	Return the saved specifications config: ordered list of dicts:
	[{"attribute": "Flute", "enabled": True, "label": "Flutes"}, ...]
	If no config has been saved yet, returns all attributes enabled by default.
	"""
	all_attrs = get_all_specification_attributes()
	raw = _read_display_product_specs_config()
	if not raw:
		return [{"attribute": a["attribute"], "enabled": True, "label": a["label"]} for a in all_attrs]

	try:
		saved = json.loads(raw)
		if not isinstance(saved, list):
			return [{"attribute": a["attribute"], "enabled": True, "label": a["label"]} for a in all_attrs]
	except Exception:
		return [{"attribute": a["attribute"], "enabled": True, "label": a["label"]} for a in all_attrs]

	saved_map = {}
	for s in saved:
		if isinstance(s, dict) and "attribute" in s:
			saved_map[s["attribute"]] = {
				"enabled": bool(s.get("enabled", True)),
				"label": (s.get("label") or "").strip()
			}
		elif isinstance(s, str):
			saved_map[s] = {"enabled": True, "label": ""}

	all_map = {a["attribute"]: a for a in all_attrs}
	result = []
	seen = set()

	# 1. Configured ones in saved order
	for s in saved:
		name = s.get("attribute") if isinstance(s, dict) else s
		if name and name in all_map and name not in seen:
			seen.add(name)
			cfg = saved_map.get(name, {})
			result.append({
				"attribute": name,
				"enabled": cfg.get("enabled", True),
				"label": cfg.get("label") or name,
			})

	# 2. Any newly discovered attributes not in saved config (enabled by default)
	for a in all_attrs:
		name = a["attribute"]
		if name not in seen:
			seen.add(name)
			result.append({
				"attribute": name,
				"enabled": True,
				"label": name,
			})

	return result


@frappe.whitelist()
def save_display_product_specs_config(config):
	"""
	Persist the ordered list of enabled specification attributes and custom labels.
	Requires System Manager or Website Manager role.
	config: JSON list of dicts: [{"attribute": "Flute", "enabled": true, "label": "Number of Flutes"}, ...]
	"""
	frappe.only_for(["System Manager", "Website Manager"])

	if isinstance(config, str):
		config = json.loads(config)

	if not isinstance(config, list):
		frappe.throw("config must be a list")

	cleaned = []
	for item in config:
		if isinstance(item, dict) and "attribute" in item:
			cleaned.append({
				"attribute": str(item["attribute"]),
				"enabled": bool(item.get("enabled", True)),
				"label": str(item.get("label", "") or "").strip()
			})
		elif isinstance(item, str):
			cleaned.append({
				"attribute": str(item),
				"enabled": True,
				"label": ""
			})

	_write_display_product_specs_config(json.dumps(cleaned))
	return {"success": True}


@frappe.whitelist(allow_guest=True)
def get_items_by_tool_family(tool_family, material=None, start=0, page_length=20):
	"""
	Return published Website Item data for a given Tool Family (and optionally Material).
	Uses SQL LIKE on item_name — no DB schema change needed.

	Returns the same shape as webshop's get_product_filter_data items list so
	product-card rendering code can reuse the same buildProductCard() helper.
	"""
	tf_pattern = build_tool_family_like_pattern(tool_family)
	params = [tf_pattern]
	material_clause = ""
	if material:
		mat_pattern = build_material_like_pattern(material)
		material_clause = "AND i.item_name LIKE %s"
		params.append(mat_pattern)

	rows = frappe.db.sql(
		f"""
		SELECT
			wi.name,
			wi.item_code,
			i.item_name,
			wi.web_item_name,
			i.image AS image,
			i.description AS description,
			wi.website_image,
			wi.short_description,
			wi.route,
			wi.published,
			wi.brand,
			i.item_group,
			COALESCE(ip.price_list_rate, 0) AS price
		FROM `tabWebsite Item` wi
		INNER JOIN `tabItem` i ON i.name = wi.item_code
		LEFT JOIN `tabItem Price` ip
			ON ip.name = (
				SELECT ip2.name FROM `tabItem Price` ip2
				WHERE ip2.item_code = wi.item_code
				  AND ip2.selling = 1
				  AND ip2.price_list = (
					SELECT value FROM `tabSingles`
					WHERE doctype = 'Webshop Settings'
					  AND field = 'price_list'
					LIMIT 1
				  )
				ORDER BY COALESCE(ip2.valid_from, '1970-01-01') DESC, ip2.modified DESC
				LIMIT 1
			)
		WHERE wi.published = 1
		  AND i.item_name LIKE %s
		  {material_clause}
		ORDER BY wi.web_item_name
		LIMIT %s OFFSET %s
		""",
		params + [int(page_length), int(start)],
		as_dict=True,
	)

	_attach_stock_status(rows)

	return {"items": rows, "total": len(rows)}


CATALOG_PAGE_SIZE = 12
MAX_CATALOG_PAGE_SIZE = 50

_CATALOG_SORT_ORDER = {
	"default": "wi.web_item_name, wi.name",
	"alpha": "wi.web_item_name, wi.name",
	"price-asc": "price ASC, wi.web_item_name, wi.name",
	"price-desc": "price DESC, wi.web_item_name, wi.name",
}


def _attach_stock_status(items):
	"""Populate `stock_qty` and `in_stock` from `tabBin` in a single query."""
	if not items:
		return
	codes = list({row.get("item_code") for row in items if row.get("item_code")})
	if not codes:
		for row in items:
			row["stock_qty"] = 0
			row["in_stock"] = False
		return

	placeholders = ", ".join(["%s"] * len(codes))
	bin_rows = frappe.db.sql(
		f"""
		SELECT item_code, COALESCE(SUM(actual_qty), 0) AS total_qty
		FROM `tabBin`
		WHERE item_code IN ({placeholders})
		GROUP BY item_code
		""",
		codes,
		as_dict=True,
	)
	qty_map = {r.item_code: float(r.total_qty or 0) for r in bin_rows}
	for row in items:
		qty = qty_map.get(row.get("item_code"), 0.0)
		row["stock_qty"] = qty
		row["in_stock"] = qty > 0


def _catalog_page(items, page, size, total):
	return {
		"items": items,
		"page": page,
		"size": size,
		"total": total,
		"totalPages": math.ceil(total / size),
	}


def _expand_brand_values(brand_vals):
	"""
	Given a list of brand names or abbreviations (e.g. ['DJ']), find any corresponding
	attribute_value or abbr from Item Attribute Value so queries match both the abbreviation
	and the full brand name.
	"""
	if not brand_vals:
		return []
	placeholders = ", ".join(["%s"] * len(brand_vals))
	try:
		rows = frappe.db.sql(
			f"""
			SELECT DISTINCT iav.attribute_value, iav.abbr
			FROM `tabItem Attribute Value` iav
			WHERE iav.parent LIKE '%%Brand%%'
			  AND (iav.attribute_value IN ({placeholders}) OR iav.abbr IN ({placeholders}))
			""",
			tuple(brand_vals) + tuple(brand_vals),
			as_dict=True,
		)
	except Exception:
		rows = []

	expanded = set(brand_vals)
	for r in rows:
		if r.get("attribute_value"):
			expanded.add(r["attribute_value"])
		if r.get("abbr"):
			expanded.add(r["abbr"])
	return list(expanded)


@frappe.whitelist(allow_guest=True)
def get_catalog_products(
	tool_family=None,
	material=None,
	item_group=None,
	attribute_filters=None,
	field_filters=None,
	search=None,
	sort=None,
	page=1,
	size=CATALOG_PAGE_SIZE,
):
	"""
	Unified catalog product endpoint that returns item master image and description.
	Combines:
	  - Tool Family filter (parsed from item_name via LIKE)
	  - Material filter (parsed from item_name via LIKE)
	  - Item Group filter
	  - ERP Attribute filters (with brand abbreviation/full name expansion)
	  - Brand field filter
	  - Text search
	"""
	if isinstance(attribute_filters, str):
		attribute_filters = json.loads(attribute_filters) if attribute_filters else {}
	if isinstance(field_filters, str):
		field_filters = json.loads(field_filters) if field_filters else {}

	attribute_filters = attribute_filters or {}
	field_filters = field_filters or {}
	page = max(1, frappe.utils.cint(page))
	size = frappe.utils.cint(size)
	size = min(size, MAX_CATALOG_PAGE_SIZE) if size > 0 else CATALOG_PAGE_SIZE
	order_by = _CATALOG_SORT_ORDER.get(frappe.utils.cstr(sort), _CATALOG_SORT_ORDER["default"])
	search = frappe.utils.cstr(search).strip()

	# Build WHERE clauses for item_name-based filters.
	name_clauses = []
	params = []

	if tool_family:
		tf_list = [t.strip() for t in str(tool_family).split(",") if t.strip()]
		if tf_list:
			or_parts = " OR ".join(["i.item_name LIKE %s"] * len(tf_list))
			name_clauses.append(f"({or_parts})")
			params.extend([build_tool_family_like_pattern(tf) for tf in tf_list])

	if material:
		mat_list = [m.strip() for m in str(material).split(",") if m.strip()]
		if mat_list:
			or_parts = " OR ".join(["i.item_name LIKE %s"] * len(mat_list))
			name_clauses.append(f"({or_parts})")
			params.extend([build_material_like_pattern(m) for m in mat_list])

	# Brand field filter (mapped to Brand - الماركة Item Attribute)
	if field_filters.get("brand"):
		brands = field_filters["brand"]
		if isinstance(brands, str):
			brands = [brands]
		if "Brand - الماركة" not in attribute_filters:
			attribute_filters["Brand - الماركة"] = brands

	# Item group filter
	ig = item_group or field_filters.get("item_group")
	ig_clause = ""
	if ig:
		if isinstance(ig, str):
			ig = [ig]
		placeholders = ", ".join(["%s"] * len(ig))
		ig_clause = f"AND (i.item_group IN ({placeholders}) OR wi.item_group IN ({placeholders}))"
		params.extend(ig)
		params.extend(ig)

	# Search
	search_clause = ""
	if search:
		search_clause = "AND (wi.item_code LIKE %s OR i.item_name LIKE %s OR wi.web_item_name LIKE %s OR i.description LIKE %s OR wi.short_description LIKE %s)"
		like_search = f"%{search}%"
		params.extend([like_search] * 5)

	name_where = ("AND " + " AND ".join(name_clauses)) if name_clauses else ""

	# First: get candidate item_codes via item_name filter
	item_code_rows = frappe.db.sql(
		f"""
		SELECT wi.item_code, COALESCE(ip.price_list_rate, 0) AS price
		FROM `tabWebsite Item` wi
		INNER JOIN `tabItem` i ON i.name = wi.item_code
		LEFT JOIN `tabItem Price` ip
			ON ip.name = (
				SELECT ip2.name FROM `tabItem Price` ip2
				WHERE ip2.item_code = wi.item_code
				  AND ip2.selling = 1
				  AND ip2.price_list = (
					SELECT value FROM `tabSingles`
					WHERE doctype = 'Webshop Settings' AND field = 'price_list'
					LIMIT 1
				  )
				ORDER BY COALESCE(ip2.valid_from, '1970-01-01') DESC, ip2.modified DESC
				LIMIT 1
			)
		WHERE wi.published = 1
		  {name_where}
		  {ig_clause}
		  {search_clause}
		ORDER BY {order_by}
		""",
		params,
		as_list=True,
	)
	item_codes = list(dict.fromkeys(r[0] for r in item_code_rows))

	if not item_codes:
		return _catalog_page([], 1, size, 0)

	# Second: apply attribute filters on the candidate set
	if attribute_filters:
		for attr_name, values in attribute_filters.items():
			if not values:
				continue
			if isinstance(values, str):
				values = [values]

			is_brand = (
				attr_name.lower() == "brand - الماركة".lower()
				or attr_name.lower() == "brand"
				or "الماركة" in attr_name
			)

			if is_brand:
				expanded_brands = _expand_brand_values(values)
				brand_placeholders = ", ".join(["%s"] * len(expanded_brands))
				matching = frappe.db.sql(
					f"""
					SELECT DISTINCT wi.item_code
					FROM `tabWebsite Item` wi
					INNER JOIN `tabItem` i ON i.name = wi.item_code
					LEFT JOIN `tabItem Variant Attribute` iva
						ON iva.parent = wi.item_code
						AND (iva.attribute = %s OR iva.attribute LIKE '%%Brand%%')
					WHERE wi.item_code IN ({", ".join(["%s"] * len(item_codes))})
					  AND (
						  iva.attribute_value IN ({brand_placeholders})
						  OR wi.brand IN ({brand_placeholders})
						  OR i.brand IN ({brand_placeholders})
					  )
					""",
					[attr_name] + item_codes + list(expanded_brands) + list(expanded_brands) + list(expanded_brands),
					as_list=True,
				)
			else:
				placeholders = ", ".join(["%s"] * len(values))
				matching = frappe.db.sql(
					f"""
					SELECT DISTINCT iva.parent
					FROM `tabItem Variant Attribute` iva
					WHERE iva.parent IN ({", ".join(["%s"] * len(item_codes))})
					  AND iva.attribute = %s
					  AND iva.attribute_value IN ({placeholders})
					""",
					item_codes + [attr_name] + list(values),
					as_list=True,
				)
			matched = {r[0] for r in matching}
			item_codes = [code for code in item_codes if code in matched]
			if not item_codes:
				return _catalog_page([], 1, size, 0)

	total = len(item_codes)

	# Third: fetch full product data for the final page
	page = min(page, math.ceil(total / size))
	page_codes = item_codes[(page - 1) * size : page * size]

	placeholders = ", ".join(["%s"] * len(page_codes))
	rows = frappe.db.sql(
		f"""
		SELECT
			wi.name,
			wi.item_code,
			i.item_name,
			wi.web_item_name,
			i.image AS image,
			i.description AS description,
			wi.website_image,
			wi.short_description,
			wi.route,
			wi.brand,
			i.item_group,
			COALESCE(ip.price_list_rate, 0) AS price
		FROM `tabWebsite Item` wi
		INNER JOIN `tabItem` i ON i.name = wi.item_code
		LEFT JOIN `tabItem Price` ip
			ON ip.name = (
				SELECT ip2.name FROM `tabItem Price` ip2
				WHERE ip2.item_code = wi.item_code
				  AND ip2.selling = 1
				  AND ip2.price_list = (
					SELECT value FROM `tabSingles`
					WHERE doctype = 'Webshop Settings' AND field = 'price_list'
					LIMIT 1
				  )
				ORDER BY COALESCE(ip2.valid_from, '1970-01-01') DESC, ip2.modified DESC
				LIMIT 1
			)
		WHERE wi.item_code IN ({placeholders})
		""",
		page_codes,
		as_dict=True,
	)

	by_code = {}
	for row in rows:
		by_code.setdefault(row.item_code, row)
	items = [by_code[code] for code in page_codes if code in by_code]

	_attach_stock_status(items)

	return _catalog_page(items, page, size, total)


# ============================================================================
# Trending products — ranked by qty sold on submitted Sales Invoices.
# Computed once a day by the scheduler (see hooks.py) and stored in Singles,
# so page visits never run the aggregation and `bench clear-cache` does not
# force a recompute.
# ============================================================================

_TRENDING_SINGLES_FIELD = "custom_trending_items"
_TRENDING_STORE_LIMIT = 12  # store a few extra in case some get unpublished


def _compute_trending_item_codes(limit=_TRENDING_STORE_LIMIT):
	"""
	Rank published Website Items by net quantity sold on submitted Sales Invoices.
	Returns (credit notes) have negative qty and are netted out; items whose
	net sold qty is zero or less are excluded.
	"""
	rows = frappe.db.sql(
		"""
		SELECT sii.item_code, SUM(sii.stock_qty) AS sold_qty
		FROM `tabSales Invoice` si
		INNER JOIN `tabSales Invoice Item` sii ON sii.parent = si.name
		INNER JOIN `tabWebsite Item` wi
			ON wi.item_code = sii.item_code AND wi.published = 1
		WHERE si.docstatus = 1
		GROUP BY sii.item_code
		HAVING SUM(sii.stock_qty) > 0
		ORDER BY sold_qty DESC
		LIMIT %s
		""",
		(int(limit),),
		as_dict=True,
	)
	return [{"item_code": r.item_code, "sold_qty": float(r.sold_qty)} for r in rows]


def _write_singles_value(field, value):
	"""Upsert a raw value into tabSingles for Webshop Settings."""
	if frappe.db.sql(
		"SELECT 1 FROM `tabSingles` WHERE `doctype`=%s AND `field`=%s",
		(_SINGLES_DOCTYPE, field),
	):
		frappe.db.sql(
			"UPDATE `tabSingles` SET `value`=%s WHERE `doctype`=%s AND `field`=%s",
			(value, _SINGLES_DOCTYPE, field),
		)
	else:
		frappe.db.sql(
			"INSERT INTO `tabSingles` (`doctype`, `field`, `value`) VALUES (%s, %s, %s)",
			(_SINGLES_DOCTYPE, field, value),
		)


def refresh_trending_items():
	"""Daily scheduler job: recompute and persist the trending ranking."""
	ranking = _compute_trending_item_codes()
	payload = {"computed_on": str(frappe.utils.now_datetime()), "items": ranking}
	_write_singles_value(_TRENDING_SINGLES_FIELD, json.dumps(payload))
	frappe.db.commit()
	return payload


def _read_trending_ranking():
	"""Return stored ranking list, or None if it has never been computed."""
	rows = frappe.db.sql(
		"SELECT `value` FROM `tabSingles` WHERE `doctype`=%s AND `field`=%s",
		(_SINGLES_DOCTYPE, _TRENDING_SINGLES_FIELD),
	)
	if not rows or not rows[0][0]:
		return None
	try:
		data = json.loads(rows[0][0])
		return data.get("items", [])
	except Exception:
		return None


@frappe.whitelist(allow_guest=True)
def get_trending_products(limit=6):
	"""
	Return product cards for the home page Trending section, in ranked order.
	Reads the precomputed daily ranking; only computes on the very first call
	ever (before the scheduler has run once).
	"""
	limit = max(1, min(int(limit), _TRENDING_STORE_LIMIT))

	ranking = _read_trending_ranking()
	if ranking is None:
		ranking = refresh_trending_items()["items"]

	codes = [r["item_code"] for r in ranking]
	if not codes:
		return {"items": []}

	sold_map = {r["item_code"]: r["sold_qty"] for r in ranking}
	placeholders = ", ".join(["%s"] * len(codes))
	rows = frappe.db.sql(
		f"""
		SELECT
			wi.name,
			wi.item_code,
			i.item_name,
			wi.web_item_name,
			i.image AS image,
			i.description AS description,
			wi.website_image,
			wi.short_description,
			wi.route,
			wi.brand,
			i.item_group,
			COALESCE(ip.price_list_rate, 0) AS price
		FROM `tabWebsite Item` wi
		INNER JOIN `tabItem` i ON i.name = wi.item_code
		LEFT JOIN `tabItem Price` ip
			ON ip.name = (
				SELECT ip2.name FROM `tabItem Price` ip2
				WHERE ip2.item_code = wi.item_code
				  AND ip2.selling = 1
				  AND ip2.price_list = (
					SELECT value FROM `tabSingles`
					WHERE doctype = 'Webshop Settings' AND field = 'price_list'
					LIMIT 1
				  )
				ORDER BY COALESCE(ip2.valid_from, '1970-01-01') DESC, ip2.modified DESC
				LIMIT 1
			)
		WHERE wi.item_code IN ({placeholders})
		  AND wi.published = 1
		""",
		codes,
		as_dict=True,
	)

	# Preserve ranking order; drop duplicates from multiple price rows
	by_code = {}
	for row in rows:
		by_code.setdefault(row.item_code, row)
	items = []
	for code in codes:
		row = by_code.get(code)
		if row:
			row["sold_qty"] = sold_map.get(code, 0)
			items.append(row)
		if len(items) >= limit:
			break

	_attach_stock_status(items)

	return {"items": items}


# Guests keep their basket in the browser, because building one on the
# server would mean creating a Customer for somebody who has not proved
# who they are - the exact thing custom_webshop.signup exists to prevent.
# The browser therefore holds nothing but item codes and quantities, and
# asks for the rest here. Capped so the endpoint cannot be turned into a
# bulk export of the catalogue.
MAX_CART_PREVIEW_ITEMS = 50


@frappe.whitelist(allow_guest=True)
def get_cart_preview(item_codes):
	"""Names, images and prices for the items in a guest's basket.

	Restricted to *published* Website Items, so this cannot be used to
	read anything a visitor could not already see on the shop, and it
	reads the same price list the catalogue does, so the drawer shows a
	guest what the shop shows them.

	Unknown or unpublished codes are simply absent from the result. The
	caller treats a missing code as an item to drop, which is also how a
	basket recovers when something is unpublished while it sits there.

	Args:
		item_codes: a list of item codes, or its JSON string.

	Returns:
		A list of dicts: item_code, item_name, web_item_name, image,
		route and price.
	"""
	if isinstance(item_codes, str):
		item_codes = json.loads(item_codes or "[]")

	codes = [str(code) for code in (item_codes or []) if code][:MAX_CART_PREVIEW_ITEMS]
	if not codes:
		return []

	placeholders = ", ".join(["%s"] * len(codes))
	return frappe.db.sql(
		f"""
		SELECT
			wi.item_code,
			i.item_name,
			wi.web_item_name,
			COALESCE(NULLIF(wi.website_image, ''), i.image) AS image,
			wi.route,
			COALESCE(ip.price_list_rate, 0) AS price
		FROM `tabWebsite Item` wi
		INNER JOIN `tabItem` i ON i.name = wi.item_code
		LEFT JOIN `tabItem Price` ip
			ON ip.name = (
				SELECT ip2.name FROM `tabItem Price` ip2
				WHERE ip2.item_code = wi.item_code
				  AND ip2.selling = 1
				  AND ip2.price_list = (
					SELECT value FROM `tabSingles`
					WHERE doctype = 'Webshop Settings' AND field = 'price_list'
					LIMIT 1
				  )
				ORDER BY COALESCE(ip2.valid_from, '1970-01-01') DESC, ip2.modified DESC
				LIMIT 1
			)
		WHERE wi.published = 1
		  AND wi.item_code IN ({placeholders})
		""",
		codes,
		as_dict=True,
	)


_DISPLAY_CONFIG_FIELDS = (
	"custom_display_tool_families",
	"custom_display_brands",
	"custom_display_product_specs",
	"custom_catalog_filter_config",
)


@frappe.whitelist()
def export_webshop_display_config():
	"""Export all /admin display & filter configs (no secrets) as a JSON-serializable dict."""
	frappe.only_for(["System Manager", "Website Manager"])
	configs = {}
	for field in _DISPLAY_CONFIG_FIELDS:
		rows = frappe.db.sql(
			"SELECT `value` FROM `tabSingles` WHERE `doctype`=%s AND `field`=%s",
			(_SINGLES_DOCTYPE, field),
		)
		raw = rows[0][0] if (rows and rows[0][0]) else None
		if raw:
			try:
				configs[field] = json.loads(raw)
			except Exception:
				configs[field] = raw
		else:
			configs[field] = None

	return {
		"app": "custom_webshop",
		"version": 1,
		"exported_at": str(frappe.utils.now_datetime()),
		"configs": configs,
	}


@frappe.whitelist()
def import_webshop_display_config(payload):
	"""Import /admin display & filter configs exported via export_webshop_display_config."""
	frappe.only_for(["System Manager", "Website Manager"])
	if isinstance(payload, str):
		try:
			payload = json.loads(payload)
		except Exception:
			frappe.throw("Invalid JSON file.")

	if not isinstance(payload, dict):
		frappe.throw("Invalid config payload format.")

	configs = payload.get("configs") if isinstance(payload.get("configs"), dict) else payload
	updated = []
	for field in _DISPLAY_CONFIG_FIELDS:
		if field not in configs or configs[field] is None:
			continue
		val = configs[field]
		if isinstance(val, (dict, list)):
			serialized = json.dumps(val, ensure_ascii=False)
		elif isinstance(val, str):
			# Validate JSON string before saving
			json.loads(val)
			serialized = val
		else:
			continue
		_write_singles_value(field, serialized)
		updated.append(field)

	if not updated:
		frappe.throw("No recognized display configuration sections found in the file.")

	frappe.db.commit()
	try:
		from custom_webshop.api.catalog_filters import clear_filter_cache

		clear_filter_cache()
	except Exception:
		pass
	try:
		clear_catalog_caches()
	except Exception:
		pass

	return {"success": True, "updated": updated}
