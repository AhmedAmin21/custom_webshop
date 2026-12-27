"""
Website Services API — backed by the Webshop Service DocType.

Provides guest-accessible active service listing, service request submission,
and manager-restricted CRUD endpoints for /admin.
"""

import json
import re
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, escape_html, format_datetime, get_url_to_form, now_datetime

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
		data["notify_group_jid"] = doc.get("notify_group_jid") or ""
		data["notify_group_name"] = doc.get("notify_group_name") or ""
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
		fields.extend(["notify_phone", "notify_group_jid", "notify_group_name"])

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
	notify_group_jid="",
	notify_group_name="",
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
	doc.notify_group_jid = (notify_group_jid or "").strip()
	doc.notify_group_name = (notify_group_name or "").strip()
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
	"""Return (base_url, instance, api_key, timeout) exclusively from Webshop Service WhatsApp Settings."""
	if not frappe.db.exists("DocType", "Webshop Service WhatsApp Settings"):
		return None
	try:
		cfg = frappe.get_single("Webshop Service WhatsApp Settings")
		if not cint(cfg.get("enabled")):
			return None
		base_url = (cfg.get("evolution_api_base_url") or "").strip().rstrip("/")
		instance = (cfg.get("evolution_instance_name") or "").strip()
		api_key = cfg.get_password("evolution_api_key", raise_exception=False)
		timeout = cint(cfg.get("timeout_seconds")) or 15
		if base_url and instance and api_key:
			return base_url, instance, api_key, timeout
	except Exception:
		pass
	return None


RETRY_BACKOFF_MINUTES = (2, 5, 15, 30, 60, 120)
DESK_FALLBACK_ROLES = ("Website Manager", "Sales Manager")


def _notify_desk_managers_whatsapp_failed(outbox_doc, error_msg):
	"""Create an offline-safe Frappe Desk Bell notification (no email) on WhatsApp failure."""
	try:
		role_users = frappe.get_all(
			"Has Role",
			filters={"role": ["in", list(DESK_FALLBACK_ROLES)], "parenttype": "User"},
			pluck="parent",
		)
		if not role_users:
			return
		active_users = frappe.get_all(
			"User",
			filters={"name": ["in", list(set(role_users))], "enabled": 1, "user_type": "System User"},
			pluck="name",
		)
		ref_doctype = outbox_doc.reference_doctype or "Webshop WhatsApp Outbox"
		ref_name = outbox_doc.reference_name or outbox_doc.name
		subject = _("WhatsApp alert pending retry for {0} ({1})").format(
			ref_name, outbox_doc.recipient_label or outbox_doc.recipient_jid
		)
		for user in active_users:
			notif = frappe.new_doc("Notification Log")
			notif.for_user = user
			notif.type = "Alert"
			notif.document_type = ref_doctype
			notif.document_name = ref_name
			notif.subject = subject
			notif.email_content = (
				f"<p>Evolution API could not deliver the WhatsApp notification for "
				f"<strong>{escape_html(ref_name)}</strong>. It is queued for automatic retry "
				f"(Outbox: {escape_html(outbox_doc.name)}).</p>"
				f"<p><strong>Error:</strong> {escape_html(str(error_msg or '')[:300])}</p>"
			)
			notif.flags.ignore_permissions = True
			notif.insert(ignore_permissions=True)
	except Exception:
		frappe.log_error(
			title="custom_webshop: Desk fallback notification failed",
			message=frappe.get_traceback(),
		)


def _resolve_default_group_jid():
	"""Return fallback WhatsApp group JID configured in Webshop Service WhatsApp Settings."""
	if not frappe.db.exists("DocType", "Webshop Service WhatsApp Settings"):
		return ""
	try:
		val = (frappe.db.get_single_value("Webshop Service WhatsApp Settings", "default_group_jid") or "").strip()
		if val.endswith("@g.us"):
			return val
	except Exception:
		pass
	return ""


def _resolve_default_sender_phone():
	"""Return default sender phone configured in Webshop Service WhatsApp Settings."""
	if not frappe.db.exists("DocType", "Webshop Service WhatsApp Settings"):
		return ""
	try:
		return (frappe.db.get_single_value("Webshop Service WhatsApp Settings", "sender_phone") or "").strip()
	except Exception:
		return ""


@frappe.whitelist()
def get_service_whatsapp_settings():
	"""Return dedicated Webshop Service WhatsApp Settings for /admin."""
	frappe.only_for(ADMIN_ROLES)
	if not frappe.db.exists("DocType", "Webshop Service WhatsApp Settings"):
		return {}
	cfg = frappe.get_single("Webshop Service WhatsApp Settings")
	has_key = bool(cfg.get_password("evolution_api_key", raise_exception=False))
	return {
		"enabled": 1 if cint(cfg.get("enabled")) else 0,
		"evolution_api_base_url": (cfg.get("evolution_api_base_url") or "").strip(),
		"evolution_instance_name": (cfg.get("evolution_instance_name") or "").strip(),
		"has_api_key": has_key,
		"sender_phone": (cfg.get("sender_phone") or "").strip(),
		"default_group_jid": (cfg.get("default_group_jid") or "").strip(),
		"timeout_seconds": cint(cfg.get("timeout_seconds")) or 15,
	}


@frappe.whitelist()
def save_service_whatsapp_settings(
	enabled=1,
	evolution_api_base_url="",
	evolution_instance_name="",
	evolution_api_key=None,
	sender_phone="",
	default_group_jid="",
	timeout_seconds=15,
):
	"""Save dedicated Webshop Service WhatsApp Settings from /admin."""
	frappe.only_for(ADMIN_ROLES)
	cfg = frappe.get_single("Webshop Service WhatsApp Settings")
	cfg.enabled = 1 if cint(enabled) else 0
	raw_url = (evolution_api_base_url or "").strip().rstrip("/")
	cfg.evolution_api_base_url = re.sub(r"/manager/?$", "", raw_url, flags=re.IGNORECASE).rstrip("/")
	cfg.evolution_instance_name = (evolution_instance_name or "").strip()
	if evolution_api_key is not None and str(evolution_api_key).strip():
		cfg.evolution_api_key = str(evolution_api_key).strip()
	cfg.sender_phone = (sender_phone or "").strip()
	cfg.default_group_jid = (default_group_jid or "").strip()
	cfg.timeout_seconds = cint(timeout_seconds) or 15
	cfg.flags.ignore_permissions = True
	cfg.save(ignore_permissions=True)
	if not frappe.flags.in_test:
		frappe.db.commit()
	return {"success": True, "message": _("Service WhatsApp settings saved.")}


def _resolve_sender_instance(base_url, default_instance, api_key, sender_phone, timeout=10):
	"""Pick the Evolution API instance matching sender_phone, or fall back to default_instance."""
	from custom_webshop.signup import whatsapp

	if not (sender_phone or "").strip():
		return default_instance
	return whatsapp.resolve_instance_for_phone(
		base_url,
		api_key,
		sender_phone,
		default_instance=default_instance,
		timeout=min(timeout, 10),
	)


def _send_service_whatsapp_notification(recipient, message_text, sender_phone=""):
	"""Send service request details via Evolution API (supports Group JID or E.164 phone)."""
	from custom_webshop.signup import whatsapp
	from custom_webshop.signup.identity import try_to_e164

	raw_dest = (recipient or "").strip()
	if raw_dest.endswith("@g.us"):
		dest = raw_dest
	else:
		dest = try_to_e164(raw_dest)
		if not dest:
			return False, "invalid_phone", "", "Invalid recipient phone/group JID"

	creds = _resolve_whatsapp_credentials()
	if not creds:
		err = "Missing/unreadable Evolution API credentials"
		frappe.log_error(
			title="custom_webshop: WhatsApp notification skipped (missing/unreadable Evolution API key)",
			message=f"Destination: {dest}\n{message_text}",
		)
		return False, "not_configured", "", err

	base_url, default_instance, api_key, timeout = creds
	instance = _resolve_sender_instance(base_url, default_instance, api_key, sender_phone, timeout=timeout)
	try:
		whatsapp.send_text(base_url, instance, api_key, dest, message_text, timeout=timeout)
		return True, "sent", instance, ""
	except Exception as exc:
		frappe.log_error(
			title="custom_webshop: service request WhatsApp notification failed",
			message=frappe.get_traceback(),
		)
		return False, "send_failed", instance, str(exc)[:500]


def deliver_whatsapp_outbox(outbox_name):
	"""Attempt delivery for a single Webshop WhatsApp Outbox record with backoff retry."""
	if not outbox_name or not frappe.db.exists("Webshop WhatsApp Outbox", outbox_name):
		return {"sent": False, "status": "not_found", "error": "Outbox record not found."}

	doc = frappe.get_doc("Webshop WhatsApp Outbox", outbox_name)
	if doc.status == "Sent":
		return {"sent": True, "status": "Sent", "error": ""}

	ok, _code, instance, err = _send_service_whatsapp_notification(
		doc.recipient_jid,
		doc.message,
		sender_phone=doc.sender_phone or "",
	)

	now_dt = now_datetime()
	if instance:
		doc.instance_name = instance

	if ok:
		doc.status = "Sent"
		doc.sent_at = now_dt
		doc.next_retry_at = None
		doc.last_error = ""
	else:
		doc.retry_count = cint(doc.retry_count) + 1
		max_retries = cint(doc.max_retries) or len(RETRY_BACKOFF_MINUTES)
		doc.last_error = (err or "Evolution API send failed")[:500]
		if doc.retry_count < max_retries:
			backoff_idx = min(doc.retry_count - 1, len(RETRY_BACKOFF_MINUTES) - 1)
			doc.status = "Pending Retry"
			doc.next_retry_at = add_to_date(now_dt, minutes=RETRY_BACKOFF_MINUTES[backoff_idx])
		else:
			doc.status = "Failed"
			doc.next_retry_at = None

		# Alert Desk managers immediately on the first failed delivery attempt (no email)
		if doc.retry_count == 1:
			_notify_desk_managers_whatsapp_failed(doc, doc.last_error)

	doc.flags.ignore_permissions = True
	doc.save(ignore_permissions=True)
	if not frappe.flags.in_test:
		frappe.db.commit()

	return {"sent": ok, "status": doc.status, "error": doc.last_error or ""}


def _queue_service_whatsapp_notification(
	recipient_jid,
	message_text,
	sender_phone="",
	recipient_label="",
	service_name=None,
	lead_name=None,
):
	"""Persist a Webshop WhatsApp Outbox record and enqueue immediate background delivery."""
	outbox = frappe.get_doc({
		"doctype": "Webshop WhatsApp Outbox",
		"status": "Queued",
		"service": service_name if (service_name and frappe.db.exists("Webshop Service", service_name)) else None,
		"reference_doctype": "Lead",
		"reference_name": lead_name,
		"sender_phone": (sender_phone or "").strip(),
		"recipient_jid": (recipient_jid or "").strip(),
		"recipient_label": (recipient_label or "").strip(),
		"retry_count": 0,
		"max_retries": len(RETRY_BACKOFF_MINUTES),
		"message": message_text,
	})
	outbox.flags.ignore_permissions = True
	outbox.insert(ignore_permissions=True)

	if frappe.flags.in_test:
		res = deliver_whatsapp_outbox(outbox.name)
		return outbox.name, bool(res.get("sent")), res.get("status") or "Queued"

	frappe.enqueue(
		"custom_webshop.api.services.deliver_whatsapp_outbox",
		queue="short",
		outbox_name=outbox.name,
		enqueue_after_commit=True,
	)
	return outbox.name, False, "queued"


def process_whatsapp_outbox_retries():
	"""Scheduled every 5 minutes to retry Pending Retry WhatsApp outbox messages."""
	if not frappe.db.exists("DocType", "Webshop WhatsApp Outbox"):
		return
	due_names = frappe.get_all(
		"Webshop WhatsApp Outbox",
		filters={
			"status": "Pending Retry",
			"next_retry_at": ["<=", now_datetime()],
		},
		pluck="name",
		order_by="next_retry_at asc",
		limit_page_length=25,
	)
	for name in due_names:
		try:
			deliver_whatsapp_outbox(name)
		except Exception:
			frappe.log_error(
				title=f"custom_webshop: WhatsApp outbox retry crashed ({name})",
				message=frappe.get_traceback(),
			)


@frappe.whitelist()
def get_whatsapp_groups(sender_phone=""):
	"""Fetch WhatsApp groups from Evolution API for the /admin Services Manager."""
	frappe.only_for(ADMIN_ROLES)
	from custom_webshop.signup import whatsapp

	creds = _resolve_whatsapp_credentials()
	if not creds:
		frappe.throw(_("Evolution API credentials are not configured in Webshop Service WhatsApp Settings."))

	base_url, default_instance, api_key, timeout = creds
	instance = _resolve_sender_instance(base_url, default_instance, api_key, sender_phone, timeout=timeout)
	try:
		groups = whatsapp.fetch_groups(base_url, instance, api_key, timeout=timeout)
	except Exception as exc:
		frappe.throw(_("Could not fetch WhatsApp groups from Evolution API: {0}").format(str(exc)))

	return {"instance": instance, "groups": groups}


@frappe.whitelist()
def send_test_whatsapp_group_message(group_jid, sender_phone="", service_title=""):
	"""Send a test WhatsApp message to a group from /admin to verify configuration."""
	frappe.only_for(ADMIN_ROLES)
	clean_jid = (group_jid or "").strip()
	if not clean_jid.endswith("@g.us"):
		frappe.throw(_("Invalid WhatsApp Group ID. It must end with @g.us."))

	label = (service_title or "").strip() or "Webshop Services"
	msg = (
		"✅ *رسالة اختبار من موقع CNCLeaders*\n"
		f"• *الخدمة:* {label}\n"
		f"• *الوقت:* {format_datetime(now_datetime(), 'yyyy-MM-dd HH:mm')}\n"
		"تم ربط إشعارات طلبات الخدمة بهذه المجموعة بنجاح."
	)
	ok, code, instance, err = _send_service_whatsapp_notification(
		clean_jid, msg, sender_phone=sender_phone
	)
	if not ok:
		frappe.throw(_("Failed to send test WhatsApp message ({0}): {1}").format(code, err))
	return {"success": True, "instance": instance, "message": _("Test message sent to WhatsApp group.")}


@frappe.whitelist()
def retry_whatsapp_outbox(outbox_name):
	"""Manually retry a pending/failed Webshop WhatsApp Outbox record."""
	frappe.only_for(ADMIN_ROLES)
	return deliver_whatsapp_outbox(outbox_name)


def _resolve_service_record(service_name, service_title):
	fields = ["name", "service_title", "notify_phone", "notify_group_jid", "notify_group_name"]
	if service_name and frappe.db.exists("Webshop Service", service_name):
		return frappe.db.get_value(
			"Webshop Service",
			service_name,
			fields,
			as_dict=True,
		)
	if service_title:
		return frappe.db.get_value(
			"Webshop Service",
			{"service_title": service_title},
			fields,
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
	resolved_service_name = service_row.get("name") if service_row else None
	sender_phone = _resolve_default_sender_phone() or (service_row.get("notify_phone") if service_row else None) or ""
	target_group_jid = _resolve_default_group_jid() or (service_row.get("notify_group_jid") if service_row else None) or ""
	target_group_name = (service_row.get("notify_group_name") if service_row else None) or ""

	profile = _collect_existing_party_profile(clean_phone)
	is_registered = profile["is_registered"]
	existing_contact = profile["primary_contact"]
	registered_names = profile["registered_names"]
	display_registered_name = profile["display_registered_name"]

	# Never disclose existing customer names to unauthenticated guests.
	# Match silently on the server and record full context inside the Lead for staff.
	name_matched = is_registered and any(names_match(repaired_typed_name, rn) for rn in registered_names)

	request_dt = now_datetime()
	request_time_str = format_datetime(request_dt, "yyyy-MM-dd HH:mm")

	use_existing_identity = is_registered and (name_matched or not display_registered_name)
	lead_person_name = repaired_typed_name

	if not is_registered:
		registration_status = "عميل جديد (غير مسجل)"
	elif use_existing_identity:
		registration_status = "مسجل لدينا على السيستم"
	else:
		registration_status = (
			f"الرقم مسجل باسم ({display_registered_name}) — الاسم المدخل ({repaired_typed_name}) يحتاج مراجعة"
		)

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

	# Allow repeat service requests from existing customers whose Contact
	# backfills an email_id already used on an earlier Lead.
	lead.check_email_id_is_unique = lambda: None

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
	whatsapp_status = "no_target_configured"
	whatsapp_outbox = None
	target_recipient = target_group_jid or sender_phone
	target_label = target_group_name or target_recipient
	if target_recipient:
		phone_digits = re.sub(r"\D", "", clean_phone or "")
		lead_url = get_url_to_form("Lead", lead.name)
		wa_lines = [
			"🔔 *طلب خدمة جديد من الموقع*",
			f"• *الخدمة:* {effective_service_title}",
			f"• *وقت الطلب:* {request_time_str}",
			f"• *الاسم:* {lead_person_name}",
			f"• *صفة الطلب:* {'شركة / مصنع' if clean_company else 'فردي'}",
		]
		if clean_company:
			wa_lines.append(f"• *الشركة / المصنع:* {clean_company}")
		wa_lines.append(f"• *الهاتف:* {clean_phone}")
		if phone_digits:
			wa_lines.append(f"• *محادثة سريعة:* https://wa.me/{phone_digits}")
		if clean_details:
			wa_lines.append(f"• *ملاحظات:* {clean_details}")
		wa_lines.append(f"• *رقم الـ Lead:* {lead.name}")
		wa_lines.append(f"• *رابط الـ Lead:* {lead_url}")
		whatsapp_outbox, whatsapp_sent, whatsapp_status = _queue_service_whatsapp_notification(
			recipient_jid=target_recipient,
			message_text="\n".join(wa_lines),
			sender_phone=sender_phone if target_group_jid else "",
			recipient_label=target_label,
			service_name=resolved_service_name,
			lead_name=lead.name,
		)

	if not frappe.flags.in_test:
		frappe.db.commit()

	return {
		"success": True,
		"lead": lead.name,
		"is_registered": is_registered,
		"whatsapp_sent": whatsapp_sent,
		"whatsapp_status": whatsapp_status,
		"whatsapp_outbox": whatsapp_outbox,
		"message": _("Service request submitted successfully."),
	}
