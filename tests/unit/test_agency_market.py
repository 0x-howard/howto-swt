#!/usr/bin/env python3
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from agency_market import agency_ask_options, lookup, planning_fee_for


class AgencyMarketTests(unittest.TestCase):
    def test_lookup_ximi(self):
        result = lookup(name="西米")
        self.assertGreaterEqual(result["count"], 1)
        self.assertEqual(result["agencies"][0]["name"], "西米")
        self.assertEqual(result["agencies"][0]["planning_default_cny"], 20500)

    def test_planning_fee_for_alias(self):
        hit = planning_fee_for("USummer")
        self.assertIsNotNone(hit)
        self.assertEqual(hit["name"], "美夏")
        self.assertEqual(hit["planning_default_cny"], 19300)

    def test_agency_picker_lists_names_without_prices(self):
        options = agency_ask_options()
        ids = [o["id"] for o in options]
        self.assertIn("agency:西米", ids)
        self.assertIn("agency_other", ids)
        self.assertIn("agency_unknown", ids)
        ximi = next(o for o in options if o["id"] == "agency:西米")
        self.assertEqual(ximi["label"], "西米")
        self.assertTrue(all("¥" not in option["label"] for option in options))
        self.assertTrue(all("proposed_project_cost_cny" not in option for option in options))


if __name__ == "__main__":
    unittest.main()
