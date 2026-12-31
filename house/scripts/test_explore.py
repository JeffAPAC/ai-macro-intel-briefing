import datetime as dt
import unittest

from build_pages import bars, overview_data, payment, trend_svg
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

    def test_overview_data_picks_top_movers_hot_projects_and_deduped_news(self):
        x = {
            "window": ["2025-11", "2026-10"],
            "latest": "2026-11-10",
            "lab": {"mix": {"national": {"raw": 5.0, "fixed": 2.0, "same": 1.0, "n_same": 100}}},
            "towns": [
                {"id": "100", "c": "臺北市", "d": "中正區", "u": {"y": 12.0, "n": 120}, "p": {"y": -5.0, "n": 150}},
                {"id": "220", "c": "新北市", "d": "板橋區", "u": {"y": -4.0, "n": 200}, "p": {"y": 8.0, "n": 180}},
                {"id": "300", "c": "新竹市", "d": "新竹市", "u": {"y": 99.0, "n": 50}, "p": {"y": -99.0, "n": 50}},
            ],
            "projects": [
                {"s": "A案", "t": "100", "r": 10, "m": 120.0},
                {"s": "B案", "t": "300", "r": 50, "m": 75.5},
            ],
        }
        items = [{"slug": "price-truth", "tag": "漲幅真相", "title": "T", "stat": "+1%", "stat_label": "L", "html": "<p>x</p>"}]
        news = {
            "全台房市": [{"title": "房市 新聞", "link": "https://a.test", "source": "S1", "published": "2026-12-30T08:00+08:00", "extra": 1}],
            "政策利率": [
                {"title": "房市新聞", "link": "https://dup.test", "source": "S2", "published": "2026-12-30T07:00+08:00"},
                {"title": "央行利率", "link": "https://b.test", "source": "S3", "published": "2026-12-30T09:00+08:00"},
            ],
        }
        ov = overview_data(x, items, {"national": {"score": 50}}, {"ref_price": 97.2, "sold": 23, "records": [1, 2, 3]}, news)
        self.assertEqual(ov["movers"]["u"]["up"], [{"id": "100", "l": "臺北市中正區", "v": 12.0}])
        self.assertEqual(ov["movers"]["u"]["down"], [{"id": "220", "l": "新北市板橋區", "v": -4.0}])
        self.assertEqual(ov["movers"]["p"]["up"], [{"id": "220", "l": "新北市板橋區", "v": 8.0}])
        self.assertEqual(ov["movers"]["p"]["down"], [{"id": "100", "l": "臺北市中正區", "v": -5.0}])
        self.assertEqual([p["s"] for p in ov["hot"]], ["B案", "A案"])
        self.assertEqual(ov["hot"][0]["town"], "新竹市")
        self.assertEqual(ov["project"], {"ref_price": 97.2, "sold": 23})
        self.assertEqual([n["title"] for n in ov["news"]], ["央行利率", "房市 新聞"])
        self.assertNotIn("extra", ov["news"][1])
        self.assertNotIn("html", ov["insights"][0])

    def test_trend_svg_renders_inline_chart_with_gaps_and_accessibility(self):
        labels = ["2025Q1", "2025Q2", "2025Q3", "2025Q4", "2026Q1"]
        series = [
            {"label": "預售屋", "data": [50.0, None, 55.0, 58.0, 60.0]},
            {"label": "中古大樓", "data": [40.0, 41.0, 42.0, 43.0, None]},
        ]
        markup = trend_svg("新北市板橋區", labels, series)
        self.assertIn('<svg id="trend-svg"', markup)
        self.assertIn('role="img"', markup)
        self.assertIn('tabindex="0"', markup)
        self.assertIn("新北市板橋區每季單價走勢", markup)
        self.assertIn("2026Q1：預售屋 60.0 萬/坪", markup)
        self.assertIn('class="trend-line s-pre"', markup)
        self.assertIn('class="trend-line s-used"', markup)
        self.assertIn('class="trend-legend"', markup)
        self.assertEqual(markup.count('class="trend-dot '), 8)

    def test_trend_svg_handles_single_flat_series_and_escaping(self):
        labels = ["2026Q1", "2026Q2", "2026Q3", "2026Q4"]
        markup = trend_svg("<測試區>", labels, [{"label": "中古大樓", "data": [30.0, 30.0, 30.0, 30.0]}])
        self.assertIn("&lt;測試區&gt;", markup)
        self.assertNotIn("<測試區>", markup)
        self.assertNotIn('class="trend-legend"', markup)
        self.assertEqual(trend_svg("空區", labels, [{"label": "中古大樓", "data": [None, None]}]), "")


if __name__ == "__main__":
    unittest.main()
