import frappe
from custom_webshop.api.catalog import clear_catalog_caches


def sync_item_to_website_item(doc, method=None):
	"""
	Keep Website Item names and images in sync with Item Master.
	Whenever item_name or image is changed in Item, update web_item_name, item_name,
	and website_image on Website Item.
	"""
	item_code = doc.get("item_code") or doc.name
	if not item_code:
		return

	web_items = frappe.get_all(
		"Website Item",
		filters={"item_code": item_code},
		fields=["name", "web_item_name", "item_name", "website_image"],
	)

	if not web_items:
		return

	updated = False
	for wi in web_items:
		updates = {}
		if doc.get("item_name"):
			if wi.web_item_name != doc.item_name:
				updates["web_item_name"] = doc.item_name
			if wi.item_name != doc.item_name:
				updates["item_name"] = doc.item_name

		if doc.get("image") and wi.website_image != doc.image:
			updates["website_image"] = doc.image

		if updates:
			frappe.db.set_value("Website Item", wi.name, updates, update_modified=True)
			updated = True

	if updated:
		clear_catalog_caches()


@frappe.whitelist()
def sync_all_website_items_with_item_master():
	"""
	Utility to sync all Website Items with their Item master names and images.
	"""
	frappe.only_for("System Manager")
	frappe.db.sql(
		"""
		UPDATE `tabWebsite Item` wi
		INNER JOIN `tabItem` i ON i.name = wi.item_code
		SET wi.web_item_name = i.item_name,
		    wi.item_name = i.item_name,
		    wi.website_image = COALESCE(NULLIF(i.image, ''), wi.website_image)
		WHERE wi.web_item_name != i.item_name
		   OR wi.item_name != i.item_name
		   OR (i.image IS NOT NULL AND i.image != '' AND (wi.website_image IS NULL OR wi.website_image != i.image))
		"""
	)
	frappe.db.commit()
	clear_catalog_caches()
	return {"success": True, "message": "Website item names and images synchronized with Item Master."}
