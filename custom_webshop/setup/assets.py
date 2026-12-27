# Copyright (c) 2026, ahmedamin and contributors
# For license information, please see license.txt

"""Making a rebuild actually reach the browser.

This app's pages load their CSS and JS by plain path -
`/assets/custom_webshop/js/store.js` - and Frappe serves those with
`Cache-Control: max-age=43200`. A browser that has the file keeps it for
twelve hours, so a deployed fix does not reach anyone already carrying
the old copy: the page keeps running yesterday's logic against today's
server, which reads as "the change did not work" rather than as a stale
file.

Stamping the build on every asset URL makes each build a different URL,
so the cache header goes back to being a help instead of a trap.
"""

import os
import frappe
from frappe.utils import get_build_version


_TRACKED_ASSETS = (
	"css/shop.css",
	"js/store.js",
	"js/page-shop.js",
	"js/page-catalog.js",
	"js/page-product.js",
	"js/page-admin.js",
	"js/admin-services.js",
)


def _get_asset_stamp():
	public_dir = frappe.get_app_path("custom_webshop", "public")
	mtimes = [0]
	for rel_path in _TRACKED_ASSETS:
		full_path = os.path.join(public_dir, rel_path)
		if os.path.exists(full_path):
			mtimes.append(int(os.path.getmtime(full_path)))
	return f"{get_build_version()}.{max(mtimes)}"


def add_build_version(context):
	"""Give every website page the current build stamp and shared nav state.

	Registered as `update_website_context`, so pages get it without each
	one remembering to ask.

	Args:
		context: the website context being built.
	"""
	context.build_version = _get_asset_stamp()
	try:
		context.has_active_services = bool(
			frappe.db.exists("Webshop Service", {"is_active": 1})
		)
	except Exception:
		context.has_active_services = False
