import unittest

from analyze import _zone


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
