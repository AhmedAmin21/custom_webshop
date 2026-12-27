# Copyright (c) 2026, ahmedamin and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document


class WebshopServiceWhatsAppSettings(Document):
	"""Dedicated Evolution API settings exclusively for Webshop Service notifications."""

	def validate(self):
		raw_url = (self.evolution_api_base_url or "").strip().rstrip("/")
		# Users often paste the Evolution dashboard URL ending in /manager; strip it to API root.
		raw_url = re.sub(r"/manager/?$", "", raw_url, flags=re.IGNORECASE).rstrip("/")
		self.evolution_api_base_url = raw_url
		self.evolution_instance_name = (self.evolution_instance_name or "").strip()
		self.sender_phone = (self.sender_phone or "").strip()

		raw_group = (self.default_group_jid or "").strip()
		if raw_group and not raw_group.endswith("@g.us"):
			frappe.throw(_("Default Target WhatsApp Group ID must end with @g.us."))
		self.default_group_jid = raw_group

		timeout = frappe.utils.cint(self.timeout_seconds)
		self.timeout_seconds = timeout if timeout > 0 else 15

