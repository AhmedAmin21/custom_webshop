# Copyright (c) 2026, ahmedamin and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

VALID_ICON_TYPES = ("صيانة ⚙", "سن بنط 🔧", "هندسة 📐", "تركيب 🏭")
VALID_ACCENT_COLORS = ("blue", "amber", "emerald")
VALID_IMAGE_FITS = ("contain", "cover")
VALID_IMAGE_POSITIONS = ("auto", "center", "top", "bottom", "left", "right")


class WebshopService(Document):
	"""Website service card displayed on /shop and managed via /admin."""

	def validate(self):
		self.service_title = (self.service_title or "").strip()
		if not self.service_title:
			frappe.throw(_("Service Title is required."))

		if self.icon_type not in VALID_ICON_TYPES:
			self.icon_type = VALID_ICON_TYPES[0]

		if self.accent_color not in VALID_ACCENT_COLORS:
			self.accent_color = "blue"

		self.sequence = frappe.utils.cint(self.sequence) or 1
		self.is_active = 1 if frappe.utils.cint(self.is_active) else 0

		self.background_image = (self.background_image or "").strip()
		fit_val = (self.image_fit or "").strip().lower()
		self.image_fit = fit_val if fit_val in VALID_IMAGE_FITS else "contain"
		pos_val = (self.image_position or "").strip().lower()
		self.image_position = pos_val if pos_val in VALID_IMAGE_POSITIONS else "auto"

		raw_phone = (self.notify_phone or "").strip()
		if raw_phone:
			from custom_webshop.api.services import validate_and_normalize_service_phone

			normalized, _country = validate_and_normalize_service_phone(
				raw_phone,
				country_code=getattr(self.flags, "notify_phone_country", None),
				country_name=getattr(self.flags, "notify_phone_country_name", None),
			)
			self.notify_phone = normalized
		else:
			self.notify_phone = ""

		raw_group = (self.get("notify_group_jid") or "").strip()
		if raw_group:
			if not raw_group.endswith("@g.us"):
				frappe.throw(_("Invalid WhatsApp Group ID. It must end with @g.us (e.g. 120363XXXXXXXXXXXX@g.us)."))
			self.notify_group_jid = raw_group
			self.notify_group_name = (self.get("notify_group_name") or "").strip()
		else:
			self.notify_group_jid = ""
			self.notify_group_name = ""

