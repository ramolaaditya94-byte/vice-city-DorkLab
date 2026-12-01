"""Optional: run a dork inside DorkLab through Google's Programmable Search (Custom Search JSON) API.

The project brief allows it as an alternative to opening Google ("or via the Custom Search API if configured").
Set GOOGLE_CSE_KEY and GOOGLE_CSE_ID to enable it. Without them, the button is hidden and nothing is called.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request


def search(query: str, key: str, cx: str, timeout: float = 10.0) -> tuple[list[dict], str, str]:
    """Return (items, total results, error). Each item has title, link and snippet."""
    url = "https://www.googleapis.com/customsearch/v1?" + urllib.parse.urlencode({"cx": cx, "q": query, "num": 10})
    req = urllib.request.Request(url, headers={"x-goog-api-key": key.strip()})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode()).get("error", {}).get("message", "")
        except Exception:
            msg = ""
        return [], "0", f"Google returned HTTP {e.code}. {msg}".strip()
    except Exception as e:  # noqa: BLE001
        return [], "0", f"Could not reach Google ({type(e).__name__})."
    items = [{"title": str(i.get("title", ""))[:200], "link": str(i.get("link", "")),
              "snippet": str(i.get("snippet", ""))[:300]} for i in data.get("items", []) if i.get("link", "").startswith("http")]
    total = str(data.get("searchInformation", {}).get("formattedTotalResults", len(items)))
    return items, total, ""
