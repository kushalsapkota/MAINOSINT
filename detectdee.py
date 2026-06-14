"""
DetectDee-powered username account hunting (integrated, library-clean).

Ports the site-template database + detection logic from Yvesssn/DetectDee
(github.com/piaolin/DetectDee) into Python — 375 sites with precise
existRegex / nonExistRegex / statusCode matching (fewer false positives than a
plain status-code check). No Go binary required.
"""
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

_SITES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "detectdee_sites.json")
_SITES = None

_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


def _load():
    global _SITES
    if _SITES is None:
        try:
            _SITES = json.load(open(_SITES_FILE, encoding="utf-8"))
        except Exception:
            _SITES = {}
    return _SITES


def site_count():
    return sum(1 for c in _load().values()
               if any(r.get("type") == "username" for r in c.get("detect", [])))


def _host(url):
    return re.sub(r"^https?://(www\.)?", "", url or "").split("/")[0]


def _detect(rule, cfg, username, timeout):
    """Run a single detect rule. Returns (found: bool|None, page_url). None = request failed."""
    tmpl = rule.get("url") or cfg.get("url")
    if not tmpl or "%s" not in tmpl:
        return None, ""
    url = tmpl.replace("%s", username)
    headers = dict(_HEADERS)
    h = rule.get("header")
    if isinstance(h, dict):
        headers.update({k: v for k, v in h.items() if isinstance(v, str)})
    try:
        r = requests.get(url, headers=headers, timeout=timeout, allow_redirects=True)
    except Exception:
        return None, ""
    if rule.get("existRegex"):
        try:
            found = re.search(rule["existRegex"], r.text) is not None
        except Exception:
            found = False
    elif rule.get("nonExistRegex"):
        try:
            found = re.search(rule["nonExistRegex"], r.text) is None
        except Exception:
            found = False
    elif rule.get("statusCode"):
        try:
            found = (r.status_code == int(rule["statusCode"]))
        except Exception:
            found = (r.status_code == 200)
    else:
        found = (r.status_code == 200)
    return found, (rule.get("userPage") or tmpl).replace("%s", username)


def _check(name, cfg, username, timeout, verify=True):
    """Apply DetectDee's detect rules. Returns dict if FOUND (and verified), else None.

    Accuracy guard: for status-code detection (which can false-positive on sites
    that return 200 for any handle), we re-run the SAME rule with DetectDee's
    curated `nonExistUsername`. If that known-fake handle also "matches", the
    site's detection is unreliable for our purpose → we reject the hit."""
    nc = cfg.get("nameCheck")
    if nc:
        try:
            if not re.match(nc, username):
                return None
        except re.error:
            pass

    for rule in cfg.get("detect", []):
        if rule.get("type") != "username":
            continue
        found, page = _detect(rule, cfg, username, timeout)
        if not found:
            continue
        method = ("existRegex" if rule.get("existRegex")
                  else "nonExistRegex" if rule.get("nonExistRegex")
                  else "statusCode")
        # UNIVERSAL negative control (applies to regex AND status-code detection):
        # a known-fake handle must NOT match. This kills soft-404 sites (Reddit /
        # YouTube return 200 for any handle) and loose-regex sites alike. Accuracy
        # over completeness — if a site can't tell real from fake, we omit it.
        if verify:
            for fake in (rule.get("nonExistUsername"), "qzwxmkrvbt9neh", username + "zzq7vx"):
                if not fake:
                    continue
                bfound, _ = _detect(rule, cfg, fake, timeout)
                if bfound:           # a fake handle also "matches" → unreliable → drop
                    return None
        return {"site": name, "url": page, "main": _host(cfg.get("url", "")),
                "method": method, "confidence": "high",
                "tags": [cfg.get("type")] if cfg.get("type") else []}
    return None


def username_search(username, limit=200, timeout=6, workers=40):
    """Hunt a username across DetectDee's site database. Returns the same shape as
    holmes_osint.username_search. Blocking — run off the event loop."""
    username = (username or "").strip().lstrip("@")
    if not username:
        return {"username": "", "checked": 0, "found": [], "engine": "DetectDee"}
    sites = _load()
    names = [n for n, c in sites.items()
             if any(r.get("type") == "username" for r in c.get("detect", []))]
    if limit:
        names = names[:limit]
    found = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(_check, n, sites[n], username, timeout): n for n in names}
        for fut in as_completed(futs):
            try:
                res = fut.result()
            except Exception:
                res = None
            if res:
                found.append(res)
    found.sort(key=lambda x: x["site"].lower())
    return {"username": username, "checked": len(names), "found": found, "engine": "DetectDee"}


if __name__ == "__main__":
    import sys, time
    print("username sites:", site_count())
    if len(sys.argv) > 1:
        t = time.time()
        r = username_search(sys.argv[1], limit=int(sys.argv[2]) if len(sys.argv) > 2 else 120)
        print(f"checked {r['checked']} found {len(r['found'])} in {time.time()-t:.1f}s")
        for f in r["found"]:
            print("  ", f["site"], f["url"])
