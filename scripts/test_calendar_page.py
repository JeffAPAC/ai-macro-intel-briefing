import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from morning import calendar_page


class CalendarTest(unittest.TestCase):
    def test_us_eastern_times_become_taiwan_times_with_daylight_saving(self):
        # Winter: 08:30 ET is 21:30 in Taiwan. Summer: 20:30. FOMC 14:00 ET is 03:00 or 02:00 the next day.
        self.assertEqual(calendar_page.taiwan_time("2027-01-13", "08:30"), datetime(2027, 1, 13, 21, 30))
        self.assertEqual(calendar_page.taiwan_time("2027-07-14", "08:30"), datetime(2027, 7, 14, 20, 30))
        self.assertEqual(calendar_page.taiwan_time("2027-01-27", "14:00"), datetime(2027, 1, 28, 3, 0))
        self.assertEqual(calendar_page.taiwan_time("2027-06-09", "14:00"), datetime(2027, 6, 10, 2, 0))
        # 2027 daylight saving runs from March 14 to November 7.
        self.assertFalse(calendar_page.us_dst(datetime(2027, 3, 13).date()))
        self.assertTrue(calendar_page.us_dst(datetime(2027, 3, 14).date()))
        self.assertTrue(calendar_page.us_dst(datetime(2027, 11, 6).date()))
        self.assertFalse(calendar_page.us_dst(datetime(2027, 11, 7).date()))

    def test_labels_read_naturally(self):
        self.assertEqual(calendar_page.label(datetime(2027, 1, 13, 21, 30)), "1/13（三）晚上 9:30")
        self.assertEqual(calendar_page.label(datetime(2027, 1, 28, 3, 0)), "1/28（四）凌晨 3:00")

    def test_config_holds_official_sources_and_sorted_future_dates(self):
        data = json.loads(calendar_page.CONFIG.read_text(encoding="utf-8"))["events"]
        self.assertGreater(len(data), 40)
        for e in data:
            self.assertIn(e["kind"], calendar_page.WHY)
            self.assertTrue(e["source"].startswith(("https://www.bls.gov/", "https://www.bea.gov/", "https://www.federalreserve.gov/")))
            datetime.fromisoformat(f"{e['date']}T{e['time_et']}")

    def test_past_releases_drop_off_and_home_shows_the_next_ones(self):
        with tempfile.TemporaryDirectory() as tmp:
            events = calendar_page.write(Path(tmp), datetime(2027, 1, 14, 6, 0))
            self.assertTrue(all(e["tw"] >= datetime(2027, 1, 14, 5, 0) for e in events))
            page = (Path(tmp) / "calendar.html").read_text(encoding="utf-8")
            self.assertIn("下一個重要美國數據：1/28（四）凌晨 3:00（台灣時間）公布聯準會 FOMC 利率決議", page)
            self.assertNotIn("1/13（三）", page)
        home = calendar_page.fill_home(f"a{calendar_page.MARK}b", events)
        self.assertIn('href="calendar.html"', home)
        self.assertNotIn("<!--", home)
        self.assertEqual(calendar_page.fill_home(calendar_page.MARK, []), "")


if __name__ == "__main__":
    unittest.main()
