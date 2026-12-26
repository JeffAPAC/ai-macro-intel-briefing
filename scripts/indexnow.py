"""Tell Bing (and the other IndexNow search engines) which pages just changed, right after a deploy.

ChatGPT search leans on Bing's index, so a fresh brief should reach Bing the same morning instead of waiting for a crawl.
The key is public by design: search engines check it against KEY.txt at the site root, which build-site.py publishes.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from urllib.parse import urlsplit

KEY = "e5b8763bbd20b761aac9911a777db4e4"
ENDPOINT = "https://api.indexnow.org/indexnow"


def changed(url: str, newest_day: str | None) -> list[str]:
    """The pages a deploy changes: the home page, the archive, 台股盤前, 每日財經新聞, 國外 AI 新技術, the newest day and the housing home."""
    pages = [url, f"{url}daily/index.html", f"{url}premarket/", f"{url}news/", f"{url}ai/", f"{url}tsmc-adr.html", f"{url}calendar.html", f"{url}house/", f"{url}llms.txt"]
    if newest_day:
        pages.insert(1, f"{url}daily/{newest_day}.html")
    return pages


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True, help="the published address, ending in /")
    parser.add_argument("--newest-day", help="YYYY-MM-DD of the newest daily page")
    args = parser.parse_args()
    url = args.url.replace("http://", "https://", 1).rstrip("/") + "/"  # GitHub reports http:// until HTTPS is enforced
    body = json.dumps({"host": urlsplit(url).hostname, "key": KEY, "keyLocation": f"{url}{KEY}.txt",
                       "urlList": changed(url, args.newest_day)}).encode()
    request = urllib.request.Request(ENDPOINT, data=body, headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            print(f"IndexNow: {response.status}")
    except Exception as error:  # a missed ping only means the search engines find the pages a little later
        print(f"IndexNow failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
