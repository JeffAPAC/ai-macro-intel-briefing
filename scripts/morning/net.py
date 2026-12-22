"""One polite HTTP GET."""

from __future__ import annotations

import urllib.request

from .store import REPO_URL

USER_AGENT = f"Mozilla/5.0 (compatible; AIMacroMorningBrief/2.0; +{REPO_URL})"


def http_get(url: str, timeout: int = 15) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()
