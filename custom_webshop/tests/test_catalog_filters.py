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


