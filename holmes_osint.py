"""
Mr.Holmes-style OSINT engine (integrated, library-clean).

Adapted from Lucksi/Mr.Holmes (GPL-3.0) — we reuse its username site-list
(holmes_sites.json, 150 sites) and replicate its detection logic, plus phone
intelligence via the `phonenumbers` library. No interactive menu, no Tor — just
two callable functions the FastAPI platform can use:

  username_search(username) -> live social-media account enumeration (needs net)
  phone_intel(number)       -> carrier / region / line-type / timezone (offline)
"""
import json
import os
import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests

import phonenumbers
from phonenumbers import carrier, geocoder, timezone as pn_timezone

_SITES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "holmes_sites.json")
_SITES = None

_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


def _load_sites():
    global _SITES
    if _SITES is None:
        try:
            data = json.load(open(_SITES_FILE, encoding="utf-8"))
            _SITES = data[0] if isinstance(data, list) else data
        except Exception:
            _SITES = {}
    return _SITES


def site_count():
    return len(_load_sites())


def _check_site(name, cfg, username, timeout):
    """Replicates Mr.Holmes Requests_Search detection. Returns dict if FOUND, else None."""
    tmpl = cfg.get("user")
    if not tmpl or "{}" not in tmpl:
        return None
    url = tmpl.format(username)
    method = cfg.get("Error")
    try:
        r = requests.get(url, headers=_HEADERS, timeout=timeout, allow_redirects=True)
    except Exception:
        return None

    found = False
    if method == "Status-Code":
        found = (r.status_code == 200)
    elif method == "Message":
        marker = cfg.get("text", "")
        found = bool(marker) and (marker not in r.text)
    elif method == "Response-Url":
        notfound_url = cfg.get("response", "")
        found = (r.url != notfound_url)
    else:
        found = (r.status_code == 200)

    if not found:
        return None
    return {
        "site": name,
        "url": url,
        "main": cfg.get("main", ""),
        "tags": cfg.get("Tag", []) or [],
    }


def username_search(username, limit=70, timeout=6, workers=30):
    """Enumerate a username across social/web platforms (Sherlock-style).
    Returns {username, checked, found:[...], elapsed_sites}. Blocking — callers
    should run it off the event loop."""
    username = (username or "").strip().lstrip("@")
    if not username:
        return {"username": "", "checked": 0, "found": []}
    sites = _load_sites()
    names = list(sites.keys())[:limit] if limit else list(sites.keys())
    found = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(_check_site, n, sites[n], username, timeout): n for n in names}
        for fut in as_completed(futs):
            try:
                res = fut.result()
            except Exception:
                res = None
            if res:
                found.append(res)
    found.sort(key=lambda x: x["site"].lower())
    return {"username": username, "checked": len(names), "found": found}


_LINE_TYPES = {
    phonenumbers.PhoneNumberType.MOBILE: "Mobile",
    phonenumbers.PhoneNumberType.FIXED_LINE: "Fixed line",
    phonenumbers.PhoneNumberType.FIXED_LINE_OR_MOBILE: "Fixed line or mobile",
    phonenumbers.PhoneNumberType.TOLL_FREE: "Toll free",
    phonenumbers.PhoneNumberType.PREMIUM_RATE: "Premium rate",
    phonenumbers.PhoneNumberType.VOIP: "VoIP",
    phonenumbers.PhoneNumberType.PERSONAL_NUMBER: "Personal",
    phonenumbers.PhoneNumberType.UNKNOWN: "Unknown",
}


def phone_intel(number, default_region="NP"):
    """Carrier / region / line-type / timezone for a phone number. Offline.
    Returns {ok, ...} — never raises."""
    raw = (str(number) or "").strip()
    if not raw:
        return {"ok": False, "error": "empty"}
    try:
        # If no country code given, assume Nepal (+977).
        num = phonenumbers.parse(raw, None if raw.startswith("+") else default_region)
    except Exception as e:
        return {"ok": False, "error": f"unparseable: {e}"}

    valid = phonenumbers.is_valid_number(num)
    try:
        region = geocoder.description_for_number(num, "en") or None
    except Exception:
        region = None
    try:
        car = carrier.name_for_number(num, "en") or None
    except Exception:
        car = None
    try:
        tzs = list(pn_timezone.time_zones_for_number(num)) or []
    except Exception:
        tzs = []
    ltype = _LINE_TYPES.get(phonenumbers.number_type(num), "Unknown")
    try:
        iso = phonenumbers.region_code_for_number(num) or ""
    except Exception:
        iso = ""
    return {
        "ok": True,
        "valid": bool(valid),
        "e164": phonenumbers.format_number(num, phonenumbers.PhoneNumberFormat.E164),
        "international": phonenumbers.format_number(num, phonenumbers.PhoneNumberFormat.INTERNATIONAL),
        "national": phonenumbers.format_number(num, phonenumbers.PhoneNumberFormat.NATIONAL),
        "country_code": num.country_code,
        "iso": iso,
        "region": region,
        "carrier": car,
        "line_type": ltype,
        "timezones": tzs,
    }


def _ddg_unwrap(href):
    """DuckDuckGo HTML wraps result links in a /l/?uddg= redirect; decode it."""
    if "uddg=" in href:
        m = re.search(r"uddg=([^&]+)", href)
        if m:
            return urllib.parse.unquote(m.group(1))
    if href.startswith("//"):
        return "https:" + href
    return href


def _ddg_search(query, max_results, timeout):
    """Best-effort live web search via DuckDuckGo HTML (Google blocks scraping)."""
    try:
        r = requests.post("https://html.duckduckgo.com/html/",
                          data={"q": query}, headers=_HEADERS, timeout=timeout)
        if r.status_code != 200:
            return []
    except Exception:
        return []
    out, seen = [], set()
    for href, title in re.findall(r'result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', r.text, re.S):
        url = _ddg_unwrap(href)
        text = re.sub(r"<[^>]+>", "", title).strip()
        if not url or not text:
            continue
        host = re.sub(r"^https?://(www\.)?", "", url).split("/")[0]
        if host in seen:
            continue
        seen.add(host)
        out.append({"title": text, "url": url, "site": host})
        if len(out) >= max_results:
            break
    return out


def phone_web_search(number, max_results=8, timeout=12):
    """Reverse phone-number web footprint: live search-engine results for the
    number + ready-made reverse-lookup / dork links. Best-effort; never raises."""
    pi = phone_intel(number)
    digits = re.sub(r"\D", "", str(number))
    e164 = pi.get("e164", "") if pi.get("ok") else ("+" + digits if digits else "")
    intl_nospace = e164.lstrip("+")

    # Live web search — try the most specific variant first, then the bare digits.
    mentions = []
    for variant in [v for v in (e164, intl_nospace, digits) if v]:
        mentions = _ddg_search('"%s"' % variant, max_results, timeout)
        if mentions:
            break
    # Drop number-converter / calculator noise — useless for an account footprint.
    _JUNK = ("calculator", "number.rocks", "units-conversion", "milliontobillion",
             "convert", "numberword", "rapidtables", "unitconverter", "math")
    mentions = [m for m in mentions
                if not any(j in (m.get("site", "") + m.get("url", "")).lower() for j in _JUNK)]

    # Ready-made reverse-lookup & dork links (always available, no scraping).
    iso = (pi.get("iso") or "np").lower() if pi.get("ok") else "np"
    natl = re.sub(r"\D", "", pi.get("national", "")) if pi.get("ok") else digits
    q = e164 or digits
    qenc = urllib.parse.quote('"%s"' % q)
    dorks = [
        {"label": "Truecaller", "url": f"https://www.truecaller.com/search/{iso}/{natl or digits}"},
        {"label": "Sync.me", "url": f"https://sync.me/search/?number={intl_nospace or digits}"},
        {"label": "Facebook", "url": f"https://www.google.com/search?q=site:facebook.com+{qenc}"},
        {"label": "Instagram", "url": f"https://www.google.com/search?q=site:instagram.com+{qenc}"},
        {"label": "Twitter/X", "url": f"https://www.google.com/search?q=site:twitter.com+{qenc}"},
        {"label": "LinkedIn", "url": f"https://www.google.com/search?q=site:linkedin.com+{qenc}"},
        {"label": "Leaked files", "url": f"https://www.google.com/search?q={qenc}+(filetype:pdf+OR+filetype:xlsx+OR+filetype:csv+OR+filetype:txt)"},
        {"label": "WhatsApp", "url": f"https://wa.me/{intl_nospace or digits}"},
    ]
    return {"number": q, "mentions": mentions, "dorks": dorks, "intel": pi if pi.get("ok") else None}


_SOCIAL_SITES = [
    ("Facebook", "facebook.com"), ("Instagram", "instagram.com"),
    ("Twitter/X", "twitter.com"), ("LinkedIn", "linkedin.com"),
    ("TikTok", "tiktok.com"), ("VK", "vk.com"), ("Telegram", "t.me"),
]


def phone_social_web(number, timeout=9, workers=8):
    """Number → social-media profiles: a targeted live search of each major
    platform for the number (via DuckDuckGo `site:` dorks). Returns only hits whose
    URL is actually on that platform. Best-effort; never raises."""
    pi = phone_intel(number)
    digits = re.sub(r"\D", "", str(number))
    e164 = pi.get("e164", "") if pi.get("ok") else ("+" + digits if digits else "")
    query_num = e164 or digits
    if not query_num:
        return []

    def _one(platform, domain):
        try:
            res = _ddg_search('"%s" site:%s' % (query_num, domain), 3, timeout)
        except Exception:
            return []
        out = []
        for r in res:
            host = (r.get("site") or "").lower()
            if domain in host or domain in r.get("url", "").lower():
                out.append({"platform": platform, "url": r["url"], "title": r.get("title", "")})
        return out

    hits = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(_one, p, d) for p, d in _SOCIAL_SITES]
        for f in as_completed(futs):
            try:
                hits.extend(f.result() or [])
            except Exception:
                pass
    # Dedup by URL.
    seen, uniq = set(), []
    for h in hits:
        if h["url"] not in seen:
            seen.add(h["url"])
            uniq.append(h)
    return uniq


if __name__ == "__main__":
    import sys
    print("sites:", site_count())
    print("phone:", json.dumps(phone_intel(sys.argv[1] if len(sys.argv) > 1 else "9822118934"), ensure_ascii=False))
    if len(sys.argv) > 2:
        print("user:", json.dumps(username_search(sys.argv[2], limit=15), ensure_ascii=False))
