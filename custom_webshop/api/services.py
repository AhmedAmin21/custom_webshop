"""
Website Services API — backed by the Webshop Service DocType.

Provides guest-accessible active service listing, service request submission,
and manager-restricted CRUD endpoints for /admin.
"""

import json
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import cint, escape_html, format_datetime, now_datetime

from custom_webshop.custom_webshop.doctype.webshop_service.webshop_service import (
	VALID_ACCENT_COLORS,
	VALID_ICON_TYPES,
	VALID_IMAGE_FITS,
	VALID_IMAGE_POSITIONS,
)

from frappe.rate_limiter import rate_limit

ADMIN_ROLES = ["System Manager", "Website Manager"]

ICON_GLYPHS = {
	"صيانة ⚙": "⚙",
	"سن بنط 🔧": "🔧",
	"هندسة 📐": "📐",
	"تركيب 🏭": "🏭",
}


def _is_service_admin():
	if frappe.session.user == "Guest":
		return False
	roles = frappe.get_roles()
	return any(role in roles for role in ADMIN_ROLES)


def _parse_features(raw):
	"""Return (features_list, features_text) from newline-separated text or JSON array."""
	text = (raw or "").strip()
	if not text:
		return [], ""

	if text.startswith("["):
		try:
			parsed = json.loads(text)
			if isinstance(parsed, list):
				items = [str(item).strip() for item in parsed if str(item).strip()]
				return items, "\n".join(items)
		except Exception:
			pass

	items = [line.strip() for line in text.splitlines() if line.strip()]
	return items, "\n".join(items)


def _normalize_image_fit(value):
	val = (value or "").strip().lower()
	return val if val in VALID_IMAGE_FITS else "contain"


def _normalize_image_position(value):
	val = (value or "").strip().lower()
	return val if val in VALID_IMAGE_POSITIONS else "auto"


def _serialize_service(doc, include_private=False):
	features_list, features_text = _parse_features(doc.features)
	icon_type = doc.icon_type if doc.icon_type in VALID_ICON_TYPES else VALID_ICON_TYPES[0]
	accent_color = doc.accent_color if doc.accent_color in VALID_ACCENT_COLORS else "blue"
	data = {
		"name": doc.name,
		"service_title": doc.service_title or "",
		"description": doc.description or "",
		"features": features_list,
		"features_text": features_text,
		"icon_type": icon_type,
		"icon_glyph": ICON_GLYPHS.get(icon_type, "⚙"),
		"accent_color": accent_color,
		"background_image": doc.get("background_image") or "",
		"image_fit": _normalize_image_fit(doc.get("image_fit")),
		"image_position": _normalize_image_position(doc.get("image_position")),
		"sequence": cint(doc.sequence) or 1,
		"is_active": 1 if cint(doc.is_active) else 0,
	}
	if include_private:
		data["notify_phone"] = doc.get("notify_phone") or ""
	return data


@frappe.whitelist(allow_guest=True)
def get_services(include_inactive=0):
	"""Return ordered list of Webshop Service records."""
	is_admin = bool(cint(include_inactive)) and _is_service_admin()
	filters = {} if is_admin else {"is_active": 1}

	fields = [
		"name",
		"service_title",
		"description",
		"features",
		"icon_type",
		"accent_color",
		"background_image",
		"image_fit",
		"image_position",
		"sequence",
		"is_active",
		"creation",
	]
	if is_admin:
		fields.append("notify_phone")

	rows = frappe.get_all(
		"Webshop Service",
		filters=filters,
		fields=fields,
		order_by="sequence asc, creation asc",
	)
	return [_serialize_service(row, include_private=is_admin) for row in rows]


@frappe.whitelist()
def save_service(
	service_title,
	description="",
	features="",
	icon_type="صيانة ⚙",
	accent_color="blue",
	sequence=1,
	is_active=1,
	notify_phone="",
	notify_phone_country="EG",
	notify_phone_country_name=None,
	background_image="",
	image_fit="contain",
	image_position="auto",
	service_name=None,
):
	"""Create or update a Webshop Service record."""
	frappe.only_for(ADMIN_ROLES)

	title = (service_title or "").strip()
	if not title:
		frappe.throw(_("Service Title is required."))

	_features_list, clean_features = _parse_features(features)
	clean_icon = icon_type if icon_type in VALID_ICON_TYPES else VALID_ICON_TYPES[0]
	clean_color = accent_color if accent_color in VALID_ACCENT_COLORS else "blue"
	clean_seq = cint(sequence) or 1
	clean_active = 1 if cint(is_active) else 0

	if service_name:
		if not frappe.db.exists("Webshop Service", service_name):
			frappe.throw(_("Service record not found."), frappe.DoesNotExistError)
		doc = frappe.get_doc("Webshop Service", service_name)
	else:
		doc = frappe.new_doc("Webshop Service")

	doc.service_title = title
	doc.description = (description or "").strip()
	doc.features = clean_features
	doc.icon_type = clean_icon
	doc.accent_color = clean_color
	doc.background_image = (background_image or "").strip()
	doc.image_fit = _normalize_image_fit(image_fit)
	doc.image_position = _normalize_image_position(image_position)
	doc.sequence = clean_seq
	doc.is_active = clean_active
	doc.notify_phone = (notify_phone or "").strip()
	doc.flags.notify_phone_country = (notify_phone_country or "EG").strip().upper()
	doc.flags.notify_phone_country_name = notify_phone_country_name
	doc.flags.ignore_permissions = True
	doc.save() if service_name else doc.insert()

	if not frappe.flags.in_test:
		frappe.db.commit()

	return {
		"success": True,
		"message": _("Service saved."),
		"service": _serialize_service(doc, include_private=True),
	}


@frappe.whitelist()
def toggle_service_active(service_name, is_active):
	"""Enable or hide an existing service quickly from the admin table."""
	frappe.only_for(ADMIN_ROLES)
	if not frappe.db.exists("Webshop Service", service_name):
		frappe.throw(_("Service record not found."), frappe.DoesNotExistError)

	doc = frappe.get_doc("Webshop Service", service_name)
	doc.is_active = 1 if cint(is_active) else 0
	doc.flags.ignore_permissions = True
	doc.save()
	if not frappe.flags.in_test:
		frappe.db.commit()

	return {"success": True, "is_active": doc.is_active}


@frappe.whitelist()
def delete_service(service_name):
	"""Delete a Webshop Service record."""
	frappe.only_for(ADMIN_ROLES)
	if not frappe.db.exists("Webshop Service", service_name):
		frappe.throw(_("Service record not found."), frappe.DoesNotExistError)

	frappe.delete_doc("Webshop Service", service_name, ignore_permissions=True)
	if not frappe.flags.in_test:
		frappe.db.commit()
	return {"success": True, "message": _("Service deleted.")}


@frappe.whitelist()
def reorder_services(service_names):
	"""Persist a new display sequence matching the given list of service names."""
	frappe.only_for(ADMIN_ROLES)
	if isinstance(service_names, str):
		service_names = json.loads(service_names)

	if not isinstance(service_names, list):
		frappe.throw(_("Invalid service order payload."))

	for idx, name in enumerate(service_names, start=1):
		if frappe.db.exists("Webshop Service", name):
			frappe.db.set_value("Webshop Service", name, "sequence", idx, update_modified=True)

	if not frappe.flags.in_test:
		frappe.db.commit()
	return {"success": True, "message": _("Services reordered.")}


def _resolve_country_record(country_code=None, country_name=None):
	"""Resolve a Country DocType name from an explicit name or ISO code."""
	if country_name and frappe.db.exists("Country", country_name):
		return country_name

	code = (country_code or "").strip().lower()
	if code:
		matched = frappe.db.get_value("Country", {"code": code}, "name")
		if matched:
			return matched

	from custom_webshop.signup import settings

	default_code = (settings.get_phone_region() or "EG").strip().lower()
	return frappe.db.get_value("Country", {"code": default_code}, "name") or "Egypt"


def validate_and_normalize_service_phone(raw_phone, country_code=None, country_name=None):
	"""Validate and normalize a phone number against the selected country.

	Uses contact_enhancements.contact_hooks.normalize_and_validate_contact_phone
	so service requests enforce the exact same country numbering-plan rules as Contact.
	"""
	cleaned = (raw_phone or "").strip()
	if not cleaned:
		frappe.throw(_("يرجى إدخال رقم هاتف صحيح."))

	country_record = _resolve_country_record(country_code=country_code, country_name=country_name)
	region = (country_code or "").strip().upper()
	if not region and country_record:
		region = (frappe.db.get_value("Country", country_record, "code") or "EG").upper()

	try:
		from contact_enhancements.contact_hooks import normalize_and_validate_contact_phone

		e164_phone = normalize_and_validate_contact_phone(cleaned, country_record)
		return e164_phone, country_record
	except ImportError:
		from custom_webshop.signup.identity import to_e164

		return to_e164(cleaned, region=region or "EG"), country_record


def _phone_lookup_candidates(raw_phone, region="EG"):
	from custom_webshop.signup.identity import try_to_e164
	from custom_webshop.signup.matching import phone_variants

	phone_e164 = try_to_e164(raw_phone, region=region or "EG")
	candidates = {raw_phone}
	if phone_e164:
		candidates.update(phone_variants(phone_e164))
	return phone_e164, [p for p in candidates if p]


def _find_existing_contacts_by_phone(raw_phone):
	"""Return all existing Contact names holding this phone number (any format)."""
	phone_e164, candidate_list = _phone_lookup_candidates(raw_phone)
	found = []
	seen = set()

	def _add(name):
		if name and name not in seen:
			seen.add(name)
			found.append(name)

	if candidate_list:
		for name in frappe.get_all(
			"Contact Phone",
			filters={"parenttype": "Contact", "phone": ["in", candidate_list]},
			pluck="parent",
			order_by="creation asc",
		):
			_add(name)

	if phone_e164:
		for name in frappe.get_all(
			"Contact Phone",
			filters={"parenttype": "Contact", "custom_phone_e164": phone_e164},
			pluck="parent",
			order_by="creation asc",
		):
			_add(name)

	for field in ("mobile_no", "phone"):
		if candidate_list:
			for name in frappe.get_all(
				"Contact",
				filters={field: ["in", candidate_list]},
				pluck="name",
				order_by="creation asc",
			):
				_add(name)

	return found


def _collect_existing_party_profile(raw_phone):
	"""Discover all existing Contacts and linked parties (Customer, Supplier, etc.) for a phone."""
	_phone_e164, candidate_list = _phone_lookup_candidates(raw_phone)
	contacts = _find_existing_contacts_by_phone(raw_phone)

	party_priority = {"Customer": 0, "Supplier": 1, "Shareholder": 2, "Sales Partner": 3, "Lead": 9}
	parties = []
	seen_parties = set()

	def _add_party(doctype, name, title=None):
		key = (doctype, name)
		if not doctype or not name or key in seen_parties:
			return
		seen_parties.add(key)
		resolved_title = (title or "").strip()
		if not resolved_title:
			if doctype == "Customer":
				resolved_title = frappe.db.get_value("Customer", name, "customer_name") or name
			elif doctype == "Supplier":
				resolved_title = frappe.db.get_value("Supplier", name, "supplier_name") or name
			elif doctype == "Lead":
				resolved_title = frappe.db.get_value("Lead", name, "lead_name") or name
			else:
				resolved_title = name
		parties.append({
			"doctype": doctype,
			"name": name,
			"title": resolved_title,
		})

	if contacts:
		links = frappe.get_all(
			"Dynamic Link",
			filters={"parenttype": "Contact", "parent": ["in", contacts], "link_doctype": ["!=", "Lead"]},
			fields=["link_doctype", "link_name", "link_title"],
			order_by="idx asc, creation asc",
		)
		for row in links:
			_add_party(row.link_doctype, row.link_name, row.link_title)

	if candidate_list:
		for cust in frappe.get_all(
			"Customer",
			filters={"mobile_no": ["in", candidate_list]},
			fields=["name", "customer_name"],
		):
			_add_party("Customer", cust.name, cust.customer_name)

		for supp in frappe.get_all(
			"Supplier",
			filters={"mobile_no": ["in", candidate_list]},
			fields=["name", "supplier_name"],
		):
			_add_party("Supplier", supp.name, supp.supplier_name)

	parties.sort(key=lambda item: (party_priority.get(item["doctype"], 5), item["name"]))
	first_customer = next((p["name"] for p in parties if p["doctype"] == "Customer"), None)
	is_registered = bool(contacts or parties)

	contact_names = []
	if contacts:
		contact_rows = frappe.get_all(
			"Contact",
			filters={"name": ["in", contacts]},
			fields=["name", "full_name", "first_name", "last_name", "custom_foreign_name"],
		)
		contact_by_name = {row.name: row for row in contact_rows}
		for c_name in contacts:
			row = contact_by_name.get(c_name)
			if not row:
				continue
			full = (row.get("full_name") or " ".join(filter(None, [row.get("first_name"), row.get("last_name")]))).strip()
			if full and full not in contact_names:
				contact_names.append(full)
			foreign = (row.get("custom_foreign_name") or "").strip()
			if foreign and foreign not in contact_names:
				contact_names.append(foreign)

	party_names = [p["title"] for p in parties if p.get("title") and p["title"] != p["name"]]
	registered_names = []
	for candidate in [*contact_names, *party_names]:
		if candidate and candidate not in registered_names:
			registered_names.append(candidate)

	display_registered_name = registered_names[0] if registered_names else (contacts[0] if contacts else "")

	plain_lines = []
	for p in parties:
		label = f"{p['doctype']}: {p['name']}"
		if p["title"] and p["title"] != p["name"]:
			label += f" ({p['title']})"
		plain_lines.append(label)
	for c in contacts:
		plain_lines.append(f"Contact: {c}")

	return {
		"is_registered": is_registered,
		"contacts": contacts,
		"primary_contact": contacts[0] if contacts else None,
		"parties": parties,
		"first_customer": first_customer,
		"plain_lines": plain_lines,
		"registered_names": registered_names,
		"display_registered_name": display_registered_name,
	}


def _resolve_customer_for_company(clean_company, parties):
	"""Pick the matching ERPNext Customer for a typed company name, or None."""
	from custom_webshop.signup.identity import names_match, normalize_name

	if not clean_company:
		return None

	norm_comp = normalize_name(clean_company)
	linked_customers = [p for p in (parties or []) if p.get("doctype") == "Customer"]

	for p in linked_customers:
		if p["name"].casefold() == clean_company.casefold() or normalize_name(p.get("title")) == norm_comp:
			return p["name"]

	for p in linked_customers:
		if names_match(clean_company, p.get("title")):
			return p["name"]

	if len(norm_comp) >= 3:
		for p in linked_customers:
			norm_title = normalize_name(p.get("title"))
			if norm_title and (norm_comp in norm_title or norm_title in norm_comp):
				return p["name"]

	exact_customer = frappe.db.get_value("Customer", {"customer_name": clean_company}, "name")
	if exact_customer:
		return exact_customer

	return None


def _desk_link_html(doctype, name, label=None):
	slug = frappe.scrub(doctype).replace("_", "-")
	href = f"/app/{quote(slug, safe='-')}/{quote(str(name), safe='')}"
	text = escape_html(label or name)
	return f'<a href="{href}">{text}</a>'


def _link_lead_to_existing_contact(contact_name, lead_doc):
	"""Attach a Dynamic Link row from an existing Contact to the newly saved Lead."""
	contact_doc = frappe.get_doc("Contact", contact_name)
	already_linked = any(
		row.link_doctype == "Lead" and row.link_name == lead_doc.name
		for row in (contact_doc.links or [])
	)
	if not already_linked:
		contact_doc.append(
			"links",
			{"link_doctype": "Lead", "link_name": lead_doc.name, "link_title": lead_doc.lead_name},
		)
		contact_doc.flags.ignore_permissions = True
		contact_doc.save(ignore_permissions=True)


def _resolve_whatsapp_credentials():
	"""Return (base_url, instance, api_key, timeout) from configured settings or None."""
	from custom_webshop.signup import settings

	base_url = settings.get("evolution_api_base_url")
	instance = settings.get("evolution_instance_name")
	api_key = settings.get_evolution_api_key()
	timeout = settings.get_int("evolution_api_timeout_seconds") or 15
	if base_url and instance and api_key:
		return base_url, instance, api_key, timeout

	if frappe.db.exists("DocType", "Resharpening WhatsApp Settings"):
		try:
			rs = frappe.get_single("Resharpening WhatsApp Settings")
			rs_url = (rs.get("evoapi_url") or "").strip()
			rs_instance = (rs.get("evoapi_instance_id") or "").strip()
			rs_key = rs.get_password("evoapi_token", raise_exception=False)
			if rs_url and rs_instance and rs_key:
				return rs_url, rs_instance, rs_key, timeout
		except Exception:
			pass

	return None


def _send_service_whatsapp_notification(notify_phone, message_text):
	"""Send service request details via Evolution API WhatsApp without failing Lead creation."""
	from custom_webshop.signup import whatsapp
	from custom_webshop.signup.identity import try_to_e164

	dest_e164 = try_to_e164(notify_phone)
	if not dest_e164:
		return False, "invalid_phone"

	creds = _resolve_whatsapp_credentials()
	if not creds:
		frappe.log_error(
			title="custom_webshop: WhatsApp notification skipped (missing/unreadable Evolution API key)",
			message=f"Destination: {dest_e164}\n{message_text}",
		)
		return False, "not_configured"

	base_url, instance, api_key, timeout = creds
	try:
		whatsapp.send_text(base_url, instance, api_key, dest_e164, message_text, timeout=timeout)
		return True, "sent"
	except Exception:
		frappe.log_error(
			title="custom_webshop: service request WhatsApp notification failed",
			message=frappe.get_traceback(),
		)
		return False, "send_failed"


def _resolve_service_record(service_name, service_title):
	if service_name and frappe.db.exists("Webshop Service", service_name):
		return frappe.db.get_value(
			"Webshop Service",
			service_name,
			["name", "service_title", "notify_phone"],
			as_dict=True,
		)
	if service_title:
		return frappe.db.get_value(
			"Webshop Service",
			{"service_title": service_title},
			["name", "service_title", "notify_phone"],
			as_dict=True,
		)
	return None


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=6, seconds=60 * 60)
def submit_service_request(
	service_type,
	customer_name,
	customer_phone,
	details="",
	service_name=None,
	name_confirmation=None,
	requester_type="individual",
	company_name="",
	phone_country="EG",
	phone_country_name=None,
):
	"""Save a visitor service request as a single ERPNext Lead and notify service WhatsApp phone."""
	from custom_webshop.signup.identity import name_components, names_match, repair_name

	clean_service = (service_type or "").strip()
	clean_name = (customer_name or "").strip()
	raw_phone = (customer_phone or "").strip()
	clean_details = (details or "").strip()
	clean_requester_type = "company" if (requester_type or "").strip().lower() == "company" else "individual"
	clean_company = (company_name or "").strip() if clean_requester_type == "company" else ""
	confirm_choice = (name_confirmation or "").strip().lower()

	if not clean_service or not clean_name or not raw_phone:
		frappe.throw(_("يرجى إدخال نوع الخدمة والاسم الثلاثي ورقم الهاتف."))

	if clean_requester_type == "company" and not clean_company:
		frappe.throw(_("يرجى إدخال اسم الشركة أو المصنع."))

	if name_components(clean_name) < 3:
		frappe.throw(_("يرجى إدخال الاسم ثلاثياً على الأقل (الاسم الأول واسم الأب واسم العائلة)."))

	clean_phone, resolved_country = validate_and_normalize_service_phone(
		raw_phone,
		country_code=phone_country,
		country_name=phone_country_name,
	)

	repaired_typed_name = repair_name(clean_name) or clean_name

	service_row = _resolve_service_record(service_name, clean_service)
	effective_service_title = (service_row.get("service_title") if service_row else None) or clean_service
	notify_phone = (service_row.get("notify_phone") if service_row else None) or ""

	profile = _collect_existing_party_profile(clean_phone)
	is_registered = profile["is_registered"]
	existing_contact = profile["primary_contact"]
	registered_names = profile["registered_names"]
	display_registered_name = profile["display_registered_name"]

	name_matched = is_registered and any(names_match(repaired_typed_name, rn) for rn in registered_names)
	if is_registered and display_registered_name and not name_matched:
		if confirm_choice not in ("use_existing", "use_typed"):
			return {
				"success": False,
				"needs_confirmation": True,
				"registered_name": display_registered_name,
				"typed_name": repaired_typed_name,
			}

	request_dt = now_datetime()
	request_time_str = format_datetime(request_dt, "yyyy-MM-dd HH:mm")

	use_existing_identity = is_registered and (name_matched or confirm_choice == "use_existing" or not display_registered_name)
	lead_person_name = (
		display_registered_name
		if (confirm_choice == "use_existing" and display_registered_name)
		else repaired_typed_name
	)

	if not is_registered:
		registration_status = "عميل جديد (غير مسجل)"
	elif use_existing_identity:
		registration_status = "مسجل لدينا على السيستم"
	else:
		registration_status = f"الرقم مسجل باسم ({display_registered_name}) — العميل اختار اسم ({repaired_typed_name})"

	linked_summary = "\n".join(profile["plain_lines"]) if profile["plain_lines"] else "لا يوجد ارتباطات سابقة"

	lead_data = {
		"doctype": "Lead",
		"first_name": lead_person_name,
		"mobile_no": clean_phone,
		"whatsapp_no": clean_phone,
		"status": "Lead",
		"custom_service_type": effective_service_title,
		"custom_request_time": request_dt,
		"custom_service_details": clean_details,
		"custom_is_existing_party": 1 if is_registered else 0,
		"custom_registration_status": registration_status,
		"custom_linked_parties": linked_summary,
	}
	if resolved_country:
		lead_data["country"] = resolved_country
	if clean_company:
		lead_data["company_name"] = clean_company

	if use_existing_identity and existing_contact and frappe.get_meta("Lead").has_field("lead_primary_contact"):
		lead_data["lead_primary_contact"] = existing_contact

	if clean_requester_type == "company" and clean_company and (not is_registered or use_existing_identity):
		matched_customer = _resolve_customer_for_company(clean_company, profile["parties"])
		if matched_customer:
			lead_data["customer"] = matched_customer
			if frappe.db.exists("Lead Source", "Existing Customer"):
				lead_data["source"] = "Existing Customer"

	lead = frappe.get_doc(lead_data)

	if existing_contact:
		# Reuse the existing Contact (or prevent duplicate Contact creation if declined)
		# so contact_enhancements' unique mobile number constraint is never violated.
		lead.create_contact = lambda: None
		lead.link_to_contact = lambda: None
	else:
		def _privileged_link_to_contact():
			if lead.contact_doc:
				lead.contact_doc.append(
					"links",
					{"link_doctype": "Lead", "link_name": lead.name, "link_title": lead.lead_name},
				)
				lead.contact_doc.flags.ignore_permissions = True
				lead.contact_doc.save(ignore_permissions=True)

		lead.link_to_contact = _privileged_link_to_contact

	# Build clickable HTML summary inside the Lead's Notes table before insert
	note_html_parts = [
		f"<p><strong>الخدمة المطلوبة:</strong> {escape_html(effective_service_title)}</p>",
		f"<p><strong>وقت الطلب:</strong> {escape_html(request_time_str)}</p>",
		f"<p><strong>العميل:</strong> {escape_html(lead_person_name)} — <strong>الهاتف:</strong> {escape_html(clean_phone)}</p>",
		f"<p><strong>صفة الطلب:</strong> {'شركة / مصنع' if clean_company else 'فردي'}</p>",
	]
	if clean_company:
		note_html_parts.append(f"<p><strong>الشركة / المصنع:</strong> {escape_html(clean_company)}</p>")
	note_html_parts.append(f"<p><strong>حالة التسجيل على السيستم:</strong> {escape_html(registration_status)}</p>")
	if confirm_choice == "use_existing" and repaired_typed_name != lead_person_name:
		note_html_parts.append(f"<p><strong>الاسم المدخل في النموذج قبل التأكيد:</strong> {escape_html(repaired_typed_name)}</p>")
	if profile["parties"] or profile["contacts"]:
		links_html = []
		for p in profile["parties"]:
			lbl = f"{p['name']} ({p['title']})" if p["title"] and p["title"] != p["name"] else p["name"]
			links_html.append(f"<li><strong>{escape_html(p['doctype'])}:</strong> {_desk_link_html(p['doctype'], p['name'], lbl)}</li>")
		for c in profile["contacts"]:
			links_html.append(f"<li><strong>Contact:</strong> {_desk_link_html('Contact', c, c)}</li>")
		note_html_parts.append(f"<p><strong>الارتباطات على السيستم:</strong></p><ul>{''.join(links_html)}</ul>")
	if clean_details:
		note_html_parts.append(f"<p><strong>تفاصيل الطلب:</strong> {escape_html(clean_details)}</p>")

	if frappe.get_meta("Lead").has_field("notes"):
		lead.append("notes", {
			"note": "".join(note_html_parts),
			"added_by": frappe.session.user if frappe.session.user != "Guest" else "Administrator",
			"added_on": request_dt,
		})

	lead.flags.ignore_permissions = True
	lead.insert(ignore_permissions=True)

	if use_existing_identity and existing_contact:
		_link_lead_to_existing_contact(existing_contact, lead)
		lead.reload()

	comment_lines = [
		f"طلب خدمة من الموقع: {effective_service_title}",
		f"وقت الطلب: {request_time_str}",
		f"العميل: {lead_person_name}",
	]
	if clean_company:
		comment_lines.append(f"الشركة / المصنع: {clean_company}")
	comment_lines.extend([
		f"الهاتف / واتساب: {clean_phone}",
		f"حالة السيستم: {registration_status}",
	])
	if confirm_choice == "use_existing" and repaired_typed_name != lead_person_name:
		comment_lines.append(f"الاسم المدخل في النموذج: {repaired_typed_name}")
	if profile["plain_lines"]:
		comment_lines.append("الارتباطات:\n- " + "\n- ".join(profile["plain_lines"]))
	if clean_details:
		comment_lines.append(f"التفاصيل: {clean_details}")

	lead.add_comment("Comment", text="\n".join(comment_lines))

	whatsapp_sent = False
	whatsapp_status = "no_phone_configured"
	if notify_phone:
		wa_lines = [
			"🔔 *طلب خدمة جديد من الموقع*",
			f"• *الخدمة:* {effective_service_title}",
			f"• *وقت الطلب:* {request_time_str}",
			f"• *الاسم:* {lead_person_name}",
		]
		if clean_company:
			wa_lines.append(f"• *الشركة / المصنع:* {clean_company}")
		wa_lines.extend([
			f"• *الهاتف:* {clean_phone}",
			f"• *حالة العميل:* {registration_status}",
		])
		if profile["plain_lines"]:
			wa_lines.append("• *الارتباطات على السيستم:*")
			wa_lines.extend([f"  - {line}" for line in profile["plain_lines"]])
		if clean_details:
			wa_lines.append(f"• *التفاصيل:* {clean_details}")
		wa_lines.append(f"• *رقم الـ Lead:* {lead.name}")
		whatsapp_sent, whatsapp_status = _send_service_whatsapp_notification(notify_phone, "\n".join(wa_lines))

	if not frappe.flags.in_test:
		frappe.db.commit()

	return {
		"success": True,
		"lead": lead.name,
		"is_registered": is_registered,
		"whatsapp_sent": whatsapp_sent,
		"whatsapp_status": whatsapp_status,
		"message": _("Service request submitted successfully."),
	}
