"""Shared helpers for the condemnation scrapers: a small download cache and the
text-matching used to decide whether a resolution "condemns" something
concerning a given country.

Resolutions are matched on their full text: a resolution counts for a country
if it contains the word "condemn" (in any form) AND mentions the country. This
is the same rule for both the Security Council and the General Assembly, so the
two counts are directly comparable.
"""

import os
import re
import time
import urllib.request

CACHE = os.path.join(os.path.dirname(__file__), ".cache")
USER_AGENT = "UN-graphs/0.1 (anders.hovmoller@dryft.se)"

_CONDEMN = re.compile(r"\bcondemn", re.I)
_ISRAEL = re.compile(r"\bIsrael", re.I)

# Country aliases / historical names so resolution text still matches the
# conflict's primary country from the Wikipedia table.
ALIASES = {
    "Democratic Republic of the Congo": ["Democratic Republic of the Congo", "Zaire", "DRC"],
    "Myanmar": ["Myanmar", "Burma"],
    "Syria": ["Syria", "Syrian Arab Republic"],
    "Russia": ["Russia", "Russian Federation"],
    "Iran": ["Iran", "Islamic Republic of Iran"],
    "Tanzania": ["Tanzania", "United Republic of Tanzania"],
    "Bolivia": ["Bolivia"],
    "Venezuela": ["Venezuela"],
}


def cached_download(url, filename):
    """Download `url` to CACHE/filename once; return the local path."""
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, filename)
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return path
    print(f"  downloading {filename} ...")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=300) as resp, open(path, "wb") as f:
        f.write(resp.read())
    time.sleep(0.2)
    return path


def country_matcher(country):
    """Compiled regex matching the country name (and known aliases)."""
    names = ALIASES.get(country, [country])
    pattern = "|".join(r"\b" + re.escape(n) + r"\b" for n in names)
    return re.compile(pattern, re.I)


# Entries are (year, text, symbol). The match functions return the list of
# matching resolution symbols (e.g. "S/RES/2334(2016)", "A/RES/67/118") so the
# site can show and link each one; the count is just the list length.


def match_country(entries, country):
    """Symbols of resolutions that both condemn and mention the country."""
    matcher = country_matcher(country)
    return [sym for year, t, sym in entries if _CONDEMN.search(t) and matcher.search(t)]


def match_window(entries, start, end, place_pattern):
    """Symbols attributed to one Arab–Israeli war: resolutions adopted in
    [start, end] that condemn and mention Israel, optionally also matching a
    place keyword (e.g. Gaza / Lebanon) to separate concurrent wars."""
    place_re = re.compile(place_pattern, re.I) if place_pattern else None
    out = []
    for year, t, sym in entries:
        if year is None or not (start <= year <= end):
            continue
        if not (_CONDEMN.search(t) and _ISRAEL.search(t)):
            continue
        if place_re is not None and not place_re.search(t):
            continue
        out.append(sym)
    return out
