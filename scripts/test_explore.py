import datetime as dt
import unittest

from build_pages import bars, payment
from explore import Collector, _mix, _project_yoy, build


def raw(serial, **kw):
    return {"serial": serial, "src": "S", "city": "a", "dist": "南港區", "kind": "b", "date": "20260601", "btype": "大樓", "age": "",
            "area": "30", "price": "3000", "park": "0", "unit": "100", "rooms": "2", "floor": "八層", "tfloor": "", "project": "甲案",
            "unitno": "", "cancel": "", "special": "0", "addr": "", **kw}


def collect(rows):
    c = Collector()
    for _ in c.tap(rows):
        pass
    return list(c.rows.values())


class ExploreTests(unittest.TestCase):
    def test_later_cancellation_removes_the_earlier_record(self):
        self.assertEqual(collect([raw("1"), raw("1", cancel="1150701全部解約")]), [])

    def test_special_and_non_elevator_records_are_excluded(self):
        self.assertEqual(collect([raw("1", special="1"), raw("2", btype="透天")]), [])

    def test_mix_shift_does_not_count_as_same_project_growth(self):
        row = lambda p, u: {"city": "a", "dist": "南港區", "project": p, "wing": "A", "unit": u}  # noqa: E731
        prev = [row("低價案", 50)] * 30 + [row("高價案", 100)] * 10
        cur = [row("低價案", 50)] * 10 + [row("高價案", 100)] * 30
        m = _mix(cur, prev)
        self.assertEqual((m["raw"], m["same"], m["n_same"]), (100.0, 0.0, 2))

    def test_wing_mix_inside_a_project_is_not_a_price_drop(self):
        row = lambda w, u: {"wing": w, "unit": u}  # noqa: E731
        prev = [row("D7", 40)] * 20 + [row("D1", 22)] * 5
        cur = [row("D7", 40)] * 5 + [row("D1", 22)] * 20
        self.assertEqual(_project_yoy(cur, prev), 0.0)

    def test_build_reports_town_and_project(self):
        rows = collect([raw(str(i), price=str(1000 + i * 100)) for i in range(20)])
        x = build(rows, dt.date(2026, 12, 22))
        self.assertEqual((x["towns"][0]["id"], x["towns"][0]["p"]["n"], x["towns"][0]["p"]["t"]["2"][3]), ("115", 20, 1950))
        self.assertEqual((x["projects"][0]["s"], x["projects"][0]["n"]), ("甲案", 20))

    def test_payment_matches_known_amortization(self):
        self.assertAlmostEqual(payment(1250, 2.0), 36962, delta=1)

    def test_labels_are_escaped(self):
        self.assertNotIn("<b>", bars([("<b>", 1.0, False, None)], ""))


if __name__ == "__main__":
    unittest.main()
