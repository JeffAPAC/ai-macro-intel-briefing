import datetime as dt
import unittest

from common import TZ
from home_brief import pick_news

NOW = dt.datetime(2026, 12, 23, 6, 0, tzinfo=TZ)


def item(title, published="2026-12-22T20:00+08:00", link="https://example.com/a"):
    return {"title": title, "link": link, "source": "A", "published": published}


class HomeBriefTests(unittest.TestCase):
    def test_same_event_is_shown_once(self):
        news = {"政策利率": [item("11月五大銀行新增房貸驟減202億 利率衝近18年高"), item("青安2.0退場！11月五大銀行新增房貸驟減202億", "2026-12-22T19:00+08:00")]}
        self.assertEqual(len(pick_news(news, NOW)), 1)

    def test_old_unrelated_and_unsafe_items_are_dropped(self):
        news = {"全台房市": [item("房價創高", "2026-12-19T20:00+08:00"), item("耶誕樹點燈"), item("建商推案", link="javascript:alert(1)")]}
        self.assertEqual(pick_news(news, NOW), [])


if __name__ == "__main__":
    unittest.main()
