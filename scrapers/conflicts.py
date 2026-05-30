"""Scrape conflict death tolls from Wikipedia's "List of ongoing armed
conflicts".

The page has four wikitables sharing the header "Start of conflict | Conflict |
Continent | Location | Cumulative fatalities | ...": major wars, wars, minor
conflicts and skirmishes. We read all four (every conflict with 100+ cumulative
deaths).

For each row we extract the conflict name, start year, the primary location
country (used later to search for UN resolutions), and the cumulative death
toll. Fatality cells look like "254,000 –263,000+" or "455 +"; we take the
first number as a conservative lower bound.
"""

import re
from urllib.parse import quote

from bs4 import BeautifulSoup

from wiki import api_get

WIKI = "https://en.wikipedia.org"

PAGE = "List of ongoing armed conflicts"
SOURCE_URL = "https://en.wikipedia.org/wiki/List_of_ongoing_armed_conflicts"


def _fetch_html():
    data = api_get(
        {
            "action": "parse",
            "page": PAGE,
            "prop": "text",
            "formatversion": "2",
        }
    )
    return data["parse"]["text"]


def _first_number(text):
    """First integer in a fatality cell, e.g. '254,000 –263,000+' -> 254000."""
    m = re.search(r"\d[\d,]*", text)
    if not m:
        return None
    return int(m.group(0).replace(",", ""))


def _conflict_url(name_cell, name):
    """Link to the conflict's own Wikipedia article (first /wiki/ link in the
    Conflict cell); fall back to a Wikipedia search for the name."""
    for a in name_cell.find_all("a"):
        href = a.get("href", "")
        if href.startswith("/wiki/"):
            return WIKI + href
    return WIKI + "/w/index.php?search=" + quote(name)


def scrape_conflicts():
    soup = BeautifulSoup(_fetch_html(), "lxml")
    tables = [
        t
        for t in soup.select("table.wikitable")
        if t.find("tr").get_text(" ", strip=True).startswith("Start of conflict")
    ]

    conflicts = []
    seen = set()
    for table in tables:
        for row in table.find_all("tr")[1:]:
            cells = row.find_all(["th", "td"])
            if len(cells) < 5:
                continue
            # Drop reference superscripts and stray style blocks.
            for junk in row.select("sup, style"):
                junk.extract()

            name = cells[1].get_text(" ", strip=True).split("(")[0].strip()
            killed = _first_number(cells[4].get_text(" ", strip=True))
            country_links = [a.get_text(strip=True) for a in cells[3].find_all("a")]
            country = country_links[0] if country_links else name
            start = _first_number(cells[0].get_text(strip=True))

            if not name or killed is None or name in seen:
                continue
            seen.add(name)
            conflicts.append(
                {
                    "name": name,
                    "country": country,
                    "killed": killed,
                    "start": start,
                    # Wikipedia article for the conflict = source for the death toll.
                    "deaths_url": _conflict_url(cells[1], name),
                }
            )
    return conflicts


if __name__ == "__main__":
    for c in scrape_conflicts():
        print(f"{c['killed']:>10,}  {c['country']:<22}  {c['name']}")
