import datetime as dt
import unittest
from unittest.mock import patch

from analyze import _zone, analyze


class ZoneTests(unittest.TestCase):
    zones = {
        "core": {"keywords": ["Core block"]},
        "outer": {"keywords": ["Outer road"]},
        "mid": {"keywords": ["Mid street", ""]},
    }

    def test_recognized_address_takes_priority_over_project_name(self):
        self.assertEqual(_zone("36 Outer road", "Core block Estate", self.zones), "outer")

    def test_address_without_a_zone_falls_back_to_project_name(self):
        self.assertEqual(_zone("Unclassified address", "Outer road Estate", self.zones), "outer")

    def test_unmatched_records_do_not_fall_into_mid(self):
        self.assertEqual(_zone("Unclassified address", "Other Estate", self.zones), "unknown")

    def test_unknown_presales_remain_in_district_totals_only(self):
        fixture = {
            "city": "a", "dist": "Test District", "date": "20261110", "project": "Example Estate",
            "unitno": "A-01", "kind": "b", "price": 3000, "park": 0, "floor": "8",
            "area": 30, "rooms": "3", "tfloor": "12", "cancel": "", "special": 0,
            "btype": "大樓", "age": None, "src": "fixture",
        }
        rows = [
            {**fixture, "serial": "U", "addr": "Unclassified address", "unit": 100},
            {**fixture, "serial": "M", "addr": "Mid street", "unit": 80},
        ]
        cfg = {
            "focus_city": "a", "focus_district": "Test District", "nearby_keywords": [],
            "my_project": {"aliases": [], "list_price_low": 80, "list_price_high": 100},
            "nangang_zones": {key: {**value, "label": key} for key, value in self.zones.items()},
        }
        with patch("analyze.today_tw", return_value=dt.date(2026, 12, 20)):
            district = analyze(rows, cfg, {}, None)["nangang"]
        self.assertEqual(district["kpi"]["presale"]["m12"], 90)
        self.assertEqual(district["zones"]["mid"]["kpi"]["presale"]["m12"], 80)
        self.assertEqual(district["zone_coverage"], {"presale_n12": 2, "unknown_presale_n12": 1})
        self.assertIn("unknown", {row["zone"] for row in district["recent"]})
