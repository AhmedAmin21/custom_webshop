# Copyright (c) 2026, ahmedamin and contributors
# For license information, please see license.txt

import json
import frappe
from frappe.tests.utils import FrappeTestCase

from custom_webshop.api import catalog, catalog_filters


class TestCatalogFilters(FrappeTestCase):
    def setUp(self):
        super().setUp()
        catalog_filters.clear_filter_cache()
        # Backup existing config
        self._orig_config = catalog_filters._read_config()

    def tearDown(self):
        catalog_filters._write_config(self._orig_config)
        catalog_filters.clear_filter_cache()
        super().tearDown()

    def test_merge_config_defaults(self):
        """When no config is saved, all discovered sections and values are enabled with natural labels."""
        discovered = [
            {"key": "tool_family", "type": "tool_family", "name": "Cutting Tool", "values": ["SEM", "FEM", "DR"]},
            {"key": "material", "type": "material", "name": "Material", "values": ["C", "HSS"]},
        ]
        merged = catalog_filters.merge_config({"sections": []}, discovered)
        self.assertEqual(len(merged), 2)
        self.assertEqual(merged[0]["key"], "tool_family")
        self.assertTrue(merged[0]["enabled"])
        self.assertEqual(len(merged[0]["values"]), 3)
        self.assertEqual(merged[0]["values"][0]["value"], "SEM")
        self.assertTrue(merged[0]["values"][0]["enabled"])
        self.assertFalse(merged[0]["values"][0]["custom"])

    def test_merge_config_reordering_and_overrides(self):
        """Saved order, custom labels, and disabled status are respected."""
        discovered = [
            {"key": "tool_family", "type": "tool_family", "name": "Cutting Tool", "values": ["SEM", "FEM"]},
            {"key": "material", "type": "material", "name": "Material", "values": ["C", "HSS"]},
            {"key": "brand", "type": "brand", "name": "Brand", "attribute": "Brand - الماركة", "values": ["BrandA", "BrandB"]},
        ]
        saved_config = {
            "sections": [
                {
                    "key": "material",
                    "enabled": True,
                    "title": "Base Material",
                    "values": [
                        {"value": "C", "label": "Solid Carbide", "enabled": True},
                        {"value": "HSS", "label": "", "enabled": False},
                        {"value": "CERAMIC", "label": "Ceramic Tip", "enabled": True, "custom": True},
                    ]
                },
                {
                    "key": "tool_family",
                    "enabled": False,
                    "values": []
                }
            ]
        }
        merged = catalog_filters.merge_config(saved_config, discovered)

        # Order must be material, tool_family, brand (brand was unconfigured so it's placed after configured ones)
        self.assertEqual([s["key"] for s in merged], ["material", "tool_family", "brand"])

        mat_sec = merged[0]
        self.assertEqual(mat_sec["title"], "Base Material")
        self.assertTrue(mat_sec["enabled"])

        c_val = next(v for v in mat_sec["values"] if v["value"] == "C")
        self.assertEqual(c_val["label"], "Solid Carbide")
        self.assertTrue(c_val["enabled"])

        hss_val = next(v for v in mat_sec["values"] if v["value"] == "HSS")
        self.assertFalse(hss_val["enabled"])

        # Custom value must be present
        ceramic_val = next(v for v in mat_sec["values"] if v["value"] == "CERAMIC")
        self.assertTrue(ceramic_val["custom"])
        self.assertEqual(ceramic_val["label"], "Ceramic Tip")

        # Tool family is disabled
        tf_sec = merged[1]
        self.assertFalse(tf_sec["enabled"])

    def test_merge_folders_grouping(self):
        """Folders in tool_family group tools and prevent duplication."""
        discovered = [
            {"key": "tool_family", "type": "tool_family", "name": "Cutting Tool", "values": ["DR", "HV", "HB", "SEM"]}
        ]
        saved_config = {
            "sections": [
                {
                    "key": "tool_family",
                    "enabled": True,
                    "folders": [
                        {"id": "f_drill", "label": "Drilling Tools", "enabled": True, "values": ["DR", "HV", "HB"]}
                    ],
                    "values": []
                }
            ]
        }
        merged = catalog_filters.merge_config(saved_config, discovered)
        tf_sec = merged[0]
        self.assertEqual(len(tf_sec["folders"]), 1)
        self.assertEqual(tf_sec["folders"][0]["label"], "Drilling Tools")
        self.assertEqual(tf_sec["folders"][0]["values"], ["DR", "HV", "HB"])

        # Public sections must place grouped tools inside the folder and remove from top-level
        public = catalog_filters.build_public_sections(merged)
        self.assertEqual(len(public), 1)
        pub_tf = public[0]
        self.assertEqual(len(pub_tf["folders"]), 1)
        self.assertEqual([v["value"] for v in pub_tf["folders"][0]["values"]], ["DR", "HV", "HB"])
        # Only SEM should remain at top-level
        self.assertEqual([v["value"] for v in pub_tf["values"]], ["SEM"])

    def test_normalize_config_validation(self):
        """Test server-side validation rules."""
        # Invalid characters in custom values
        bad_val_payload = [
            {
                "key": "tool_family",
                "enabled": True,
                "values": [{"value": "BAD,CODE", "custom": True}]
            }
        ]
        with self.assertRaises(frappe.ValidationError):
            catalog_filters.normalize_config(bad_val_payload)

        # Empty folder label
        bad_folder_payload = [
            {
                "key": "tool_family",
                "enabled": True,
                "folders": [{"label": "   ", "values": ["DR"]}]
            }
        ]
        with self.assertRaises(frappe.ValidationError):
            catalog_filters.normalize_config(bad_folder_payload)

        # Duplicate tool across folders
        dup_folder_payload = [
            {
                "key": "tool_family",
                "enabled": True,
                "folders": [
                    {"label": "Folder 1", "values": ["DR"]},
                    {"label": "Folder 2", "values": ["DR"]}
                ]
            }
        ]
        with self.assertRaises(frappe.ValidationError):
            catalog_filters.normalize_config(dup_folder_payload)

    def test_custom_tool_family_integration(self):
        """Custom tool families are surfaced in catalog.get_all_tool_families() for the home page carousel."""
        custom_payload = [
            {
                "key": "tool_family",
                "enabled": True,
                "values": [
                    {"value": "CUSTOMTEST", "label": "Custom Test Tool", "enabled": True, "custom": True}
                ]
            }
        ]
        normalized = catalog_filters.normalize_config(custom_payload)
        catalog_filters._write_config(normalized)
        catalog_filters.clear_filter_cache()

        all_tf = catalog.get_all_tool_families()
        tf_codes = [t["tool_family"] for t in all_tf]
        self.assertIn("CUSTOMTEST", tf_codes)

    def test_existing_attribute_search_value_override(self):
        """Existing attribute search value can be customized and surfaces in public filters."""
        discovered = [
            {"key": "attr:Diameter", "type": "attribute", "name": "Diameter", "attribute": "Diameter", "values": ["6mm", "8mm"]}
        ]
        saved_config = {
            "sections": [
                {
                    "key": "attr:Diameter",
                    "enabled": True,
                    "values": [
                        {"value": "6mm", "search_value": "6.0mm", "label": "6 Millimeters", "enabled": True}
                    ]
                }
            ]
        }
        # Merge config
        merged = catalog_filters.merge_config(saved_config, discovered)
        sec = merged[0]
        v6 = next(v for v in sec["values"] if v["value"] == "6mm")
        self.assertEqual(v6["search_value"], "6.0mm")
        self.assertEqual(v6["label"], "6 Millimeters")

        # Public section check
        public = catalog_filters.build_public_sections(merged)
        self.assertEqual(len(public), 1)
        pub_v = public[0]["values"]
        self.assertEqual(pub_v[0]["value"], "6.0mm")
        self.assertEqual(pub_v[0]["label"], "6 Millimeters")
        self.assertEqual(pub_v[1]["value"], "8mm")

        # Validation test on existing attribute search_value
        bad_override_payload = [
            {
                "key": "attr:Diameter",
                "enabled": True,
                "values": [
                    {"value": "6mm", "search_value": "BAD%CODE", "enabled": True}
                ]
            }
        ]
        with self.assertRaises(frappe.ValidationError):
            catalog_filters.normalize_config(bad_override_payload)

    def test_brand_abbreviation_expansion(self):
        """Brand filtering expands abbreviation (e.g. DJ) to match full brand value (DJon) and vice versa."""
        expanded = catalog._expand_brand_values(["DJ"])
        self.assertIn("DJon", expanded)
        self.assertIn("DJ", expanded)


class TestBrandDisplay(FrappeTestCase):
    def setUp(self):
        super().setUp()
        self._orig_config = catalog._read_display_brands_config()
        frappe.set_user("Administrator")

    def tearDown(self):
        if self._orig_config is not None:
            catalog._write_display_brands_config(self._orig_config)
        else:
            frappe.db.sql(
                "DELETE FROM `tabSingles` WHERE `doctype`=%s AND `field`=%s",
                (catalog._SINGLES_DOCTYPE, catalog._BRAND_SINGLES_FIELD),
            )
            frappe.db.commit()
        super().tearDown()

    def test_get_all_brands(self):
        """get_all_brands returns a list of dictionaries with brand keys."""
        brands = catalog.get_all_brands()
        self.assertIsInstance(brands, list)
        if brands:
            self.assertIn("brand", brands[0])
            self.assertIn("description", brands[0])

    def test_get_display_brands_default_fallback(self):
        """When no config is saved, get_display_brands returns all brands."""
        frappe.db.sql(
            "DELETE FROM `tabSingles` WHERE `doctype`=%s AND `field`=%s",
            (catalog._SINGLES_DOCTYPE, catalog._BRAND_SINGLES_FIELD),
        )
        frappe.db.commit()

        display = catalog.get_display_brands()
        all_brands = catalog.get_all_brands()
        self.assertEqual(len(display), len(all_brands))
        if all_brands:
            self.assertEqual(display[0]["brand"], all_brands[0]["brand"])

    def test_save_and_get_display_brands(self):
        """Persisted custom brand order and descriptions are properly applied."""
        all_brands = catalog.get_all_brands()
        if len(all_brands) < 2:
            self.skipTest("Need at least 2 brands to test reordering")

        brand_a = all_brands[0]["brand"]
        brand_b = all_brands[1]["brand"]

        # Reverse the order and add custom description
        payload = [
            {"brand": brand_b, "description": "Top Quality Manufacturer"},
            {"brand": brand_a, "description": "Authorized Dealer"},
        ]
        res = catalog.save_display_brands(payload)
        self.assertTrue(res.get("success"))

        display = catalog.get_display_brands()
        self.assertEqual(len(display), 2)
        self.assertEqual(display[0]["brand"], brand_b)
        self.assertEqual(display[0]["description"], "Top Quality Manufacturer")
        self.assertEqual(display[1]["brand"], brand_a)
        self.assertEqual(display[1]["description"], "Authorized Dealer")

    def test_save_display_brands_role_permission(self):
        """Non-manager users cannot save brand display config."""
        frappe.set_user("Guest")
        frappe.flags.in_test = False
        try:
            with self.assertRaises(frappe.PermissionError):
                catalog.save_display_brands([{"brand": "Test"}])
        finally:
            frappe.flags.in_test = True


class TestProductVariantSpecifications(FrappeTestCase):
    def setUp(self):
        super().setUp()
        self._orig_specs_config = catalog._read_display_product_specs_config()
        frappe.set_user("Administrator")
        frappe.db.sql(
            "DELETE FROM `tabSingles` WHERE `doctype`=%s AND `field`=%s",
            (catalog._SINGLES_DOCTYPE, catalog._SPECS_SINGLES_FIELD),
        )
        frappe.db.commit()

    def tearDown(self):
        if self._orig_specs_config is not None:
            catalog._write_display_product_specs_config(self._orig_specs_config)
        else:
            frappe.db.sql(
                "DELETE FROM `tabSingles` WHERE `doctype`=%s AND `field`=%s",
                (catalog._SINGLES_DOCTYPE, catalog._SPECS_SINGLES_FIELD),
            )
            frappe.db.commit()
        super().tearDown()

    def test_get_item_variant_specifications_empty(self):
        """Empty or non-existent item code returns empty list."""
        self.assertEqual(catalog.get_item_variant_specifications(""), [])
        self.assertEqual(catalog.get_item_variant_specifications(None), [])
        self.assertEqual(catalog.get_item_variant_specifications("NON_EXISTENT_XYZ_123"), [])

    def test_get_item_variant_specifications_live_item(self):
        """Items with Item Variant Attributes return structured specifications."""
        # Check an item known to have attributes from our database inspection (e.g., HELLO-BLU-S or CW-FEM4-2)
        specs = catalog.get_item_variant_specifications("HELLO-BLU-S")
        if specs:
            labels = [s["label"] for s in specs]
            self.assertTrue("Size" in labels or "Colour" in labels)
            for s in specs:
                self.assertIn("label", s)
                self.assertIn("value", s)
                self.assertIn("description", s)
                self.assertTrue(bool(s["value"]))

    def test_get_item_variant_specifications_merges_website_specs(self):
        """Website specifications are merged if not duplicate of variant attribute."""
        class MockWebItem:
            def get(self, key, default=None):
                if key == "website_specifications":
                    class Row:
                        label = "Custom Coating"
                        description = "AlTiN Nano"
                    return [Row()]
                return default or []

        specs = catalog.get_item_variant_specifications("HELLO-BLU-S", web_item=MockWebItem())
        labels = [s["label"] for s in specs]
        self.assertIn("Custom Coating", labels)
        coating_spec = next(s for s in specs if s["label"] == "Custom Coating")
        self.assertEqual(coating_spec["value"], "AlTiN Nano")

    def _ensure_test_spec_item(self, item_code, attr_dict):
        if not frappe.db.exists("Item", item_code):
            item = frappe.get_doc({
                "doctype": "Item",
                "item_code": item_code,
                "item_name": item_code,
                "item_group": "Products",
                "stock_uom": "Nos",
                "is_stock_item": 0,
                "attributes": [{"attribute": k, "attribute_value": str(v)} for k, v in attr_dict.items()]
            })
            item.insert(ignore_permissions=True)
        else:
            item = frappe.get_doc("Item", item_code)
            item.set("attributes", [{"attribute": k, "attribute_value": str(v)} for k, v in attr_dict.items()])
            item.save(ignore_permissions=True)
        frappe.db.commit()

    def test_display_cases_for_test_items(self):
        """Verify the 3 test items created for UI display testing have 4, 8, and 12 specifications."""
        self._ensure_test_spec_item("TEST-SPEC-4ATTR", {
            "Brand - الماركة": "DJon", "Flute": "4", "Material": "Carbide", "Size": "Standard"
        })
        self._ensure_test_spec_item("TEST-SPEC-8ATTR", {
            "Brand - الماركة": "DJon", "Flute": "4", "Diameter": "6.0mm", "Shank Diameter": "6.0mm",
            "Overall Length": "50mm", "Cut Length": "15mm", "Helix Angle": "35°", "Material": "Solid Carbide"
        })
        self._ensure_test_spec_item("TEST-SPEC-12ATTR", {
            "Brand - الماركة": "ZJang", "Flute": "4", "Diameter": "12.0mm", "Shank Diameter": "12.0mm",
            "Overall Length": "75mm", "Cut Length": "30mm", "Helix Angle": "45°", "Material": "Ultra-Fine Carbide",
            "Coating": "AlTiN Nano-Composite", "Hardness": "HRC 65", "Corner Chamfer": "0.5mm x 45°", "Coolant": "Through-Tool Coolant"
        })

        specs_4 = catalog.get_item_variant_specifications("TEST-SPEC-4ATTR")
        self.assertEqual(len(specs_4), 4)

        specs_8 = catalog.get_item_variant_specifications("TEST-SPEC-8ATTR")
        self.assertEqual(len(specs_8), 8)

        specs_12 = catalog.get_item_variant_specifications("TEST-SPEC-12ATTR")
        self.assertEqual(len(specs_12), 12)

    def test_bilingual_specifications_resolution(self):
        """Item with bilingual attribute (English - Arabic) resolves cleanly."""
        self._ensure_test_spec_item("TEST-SPEC-BILINGUAL", {
            "Cutting Edge Diameter - قطر الحد القاطع": "16",
            "Tool Overall Length - الطول الكلي": "45",
        })
        specs = catalog.get_item_variant_specifications("TEST-SPEC-BILINGUAL")
        self.assertEqual(len(specs), 2)
        attr_names = [s["attribute"] for s in specs]
        self.assertIn("Cutting Edge Diameter - قطر الحد القاطع", attr_names)
        self.assertIn("Tool Overall Length - الطول الكلي", attr_names)

    def test_get_all_specification_attributes(self):
        """get_all_specification_attributes returns all discovered attributes."""
        attrs = catalog.get_all_specification_attributes()
        self.assertIsInstance(attrs, list)
        self.assertTrue(len(attrs) > 0)
        self.assertIn("attribute", attrs[0])
        self.assertIn("label", attrs[0])

    def test_save_and_apply_product_specs_config(self):
        """Admin config for product specs properly controls ordering, filtering, and custom labels."""
        orig_config = catalog._read_display_product_specs_config()
        frappe.set_user("Administrator")
        try:
            # Configure Brand first with custom label, and disable Flute
            payload = [
                {"attribute": "Brand - الماركة", "enabled": True, "label": "Manufacturer"},
                {"attribute": "Material", "enabled": True, "label": "Blade Material"},
                {"attribute": "Flute", "enabled": False, "label": "Flutes"},
            ]
            catalog.save_display_product_specs_config(payload)

            specs = catalog.get_item_variant_specifications("TEST-SPEC-4ATTR")
            labels = [s["label"] for s in specs]
            attributes = [s["attribute"] for s in specs]

            # Flute must be disabled
            self.assertNotIn("Flute", attributes)
            self.assertNotIn("Flutes", labels)

            # Brand must be first with custom label
            self.assertEqual(specs[0]["attribute"], "Brand - الماركة")
            self.assertEqual(specs[0]["label"], "Manufacturer")

            # Material must have custom label
            mat_spec = next(s for s in specs if s["attribute"] == "Material")
            self.assertEqual(mat_spec["label"], "Blade Material")
        finally:
            if orig_config:
                catalog._write_display_product_specs_config(orig_config)
            else:
                frappe.db.sql(
                    "DELETE FROM `tabSingles` WHERE `doctype`=%s AND `field`=%s",
                    (catalog._SINGLES_DOCTYPE, catalog._SPECS_SINGLES_FIELD),
                )
                frappe.db.commit()

    def test_empty_folder_creation_and_subsequent_value_addition(self):
        """Admin can save an empty folder, then subsequently assign both standard and custom tools to it."""
        # 1. Save initially empty folder
        payload_step1 = [
            {
                "key": "tool_family",
                "enabled": True,
                "values": [],
                "folders": [
                    {"id": "f_empty", "label": "Upcoming Mill Types", "enabled": True, "values": []}
                ]
            }
        ]
        normalized_step1 = catalog_filters.normalize_config(payload_step1)
        tf_step1 = normalized_step1["sections"][0]
        self.assertEqual(len(tf_step1["folders"]), 1)
        self.assertEqual(tf_step1["folders"][0]["id"], "f_empty")
        self.assertEqual(tf_step1["folders"][0]["values"], [])

        # 2. In step 2, admin adds both a standard tool ("SEM") and a custom tool ("CUSTOMMILL") to this existing folder
        payload_step2 = [
            {
                "key": "tool_family",
                "enabled": True,
                "values": [
                    {"value": "CUSTOMMILL", "label": "Custom Mill Tool", "enabled": True, "custom": True}
                ],
                "folders": [
                    {"id": "f_empty", "label": "Upcoming Mill Types", "enabled": True, "values": ["SEM", "CUSTOMMILL"]}
                ]
            }
        ]
        normalized_step2 = catalog_filters.normalize_config(payload_step2)
        tf_step2 = normalized_step2["sections"][0]
        self.assertEqual(tf_step2["folders"][0]["values"], ["SEM", "CUSTOMMILL"])

        # 3. Merging with discovered tools keeps both in the folder
        discovered = [
            {"key": "tool_family", "type": "tool_family", "name": "Cutting Tool", "values": ["SEM", "FEM", "DR"]}
        ]
        merged = catalog_filters.merge_config(normalized_step2, discovered)
        tf_merged = merged[0]
        self.assertEqual(tf_merged["folders"][0]["values"], ["SEM", "CUSTOMMILL"])

        # 4. Public catalog filter groups both tools under this folder
        public = catalog_filters.build_public_sections(merged)
        tf_public = public[0]
        self.assertEqual(len(tf_public["folders"]), 1)
        folder_pub_vals = [v["value"] for v in tf_public["folders"][0]["values"]]
        self.assertIn("SEM", folder_pub_vals)
        self.assertIn("CUSTOMMILL", folder_pub_vals)







