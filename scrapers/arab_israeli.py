"""Split the single "Arab–Israeli" conflict into its constituent wars, from the
table on https://en.wikipedia.org/wiki/Arab–Israeli_conflict
("Time | Name | Israeli deaths | Arab deaths | Notes").

Each war becomes its own point: deaths = Israeli + Arab deaths, and its UN
condemnations are matched by time window (resolutions adopted during the war's
years that condemn and mention Israel), optionally narrowed by a place keyword
so the concurrent 2023- wars (Gaza / Lebanon / Red Sea) don't all collect the
same resolutions.
"""

import re

from bs4 import BeautifulSoup

from conflicts import _first_number
from wiki import api_get

PAGE = "Arab–Israeli conflict"
WIKI = "https://en.wikipedia.org"


def _place(name):
    """Return (label, regex) for a war's locale: a clean keyword for display /
    UN-search links, and a matching regex (with aliases). (None, None) if the
    war has no distinguishing place."""
    low = name.lower()
    if "lebanon" in low or "hezbollah" in low:
        return "Lebanon", r"Lebanon|Hizbullah|Hezbollah"
    if "gaza" in low:
        return "Gaza", r"\bGaza\b"
    if "suez" in low:
        return "Suez", r"Suez|Sinai"
    if "red sea" in low:
        return "Red Sea", r"Red Sea|Houthi|Huthi"
    return None, None


def _years(time_text, current_year):
    """Parse a 'Time' cell like '1948–1949', '1967' or '2023–present'."""
    if "present" in time_text.lower():
        start = _first_number(time_text)
        return start, current_year
    nums = re.findall(r"\d{4}", time_text)
    if not nums:
        return None, None
    start = int(nums[0])
    end = int(nums[-1])
    return start, end


def _article_url(name_cell):
    for a in name_cell.find_all("a"):
        href = a.get("href", "")
        if href.startswith("/wiki/"):
            return WIKI + href
    return WIKI + "/wiki/Arab%E2%80%93Israeli_conflict"


def scrape_subconflicts(current_year):
    data = api_get({"action": "parse", "page": PAGE, "prop": "text", "formatversion": "2"})
    soup = BeautifulSoup(data["parse"]["text"], "lxml")
    table = soup.select_one("table.wikitable")

    subs = []
    for row in table.find_all("tr")[1:]:
        for junk in row.select("sup, style"):
            junk.extract()
        cells = row.find_all(["th", "td"])
        if len(cells) < 4:
            continue
        name = cells[1].get_text(" ", strip=True)
        israeli = _first_number(cells[2].get_text()) or 0
        arab = _first_number(cells[3].get_text()) or 0
        killed = israeli + arab
        start, end = _years(cells[0].get_text(" ", strip=True), current_year)
        if not name or killed <= 0 or start is None:
            continue
        label, pattern = _place(name)
        subs.append(
            {
                "name": name,
                "killed": killed,
                "start": start,
                "end": end,
                "place": pattern,
                "place_label": label,
                "deaths_url": _article_url(cells[1]),
            }
        )
    return subs


if __name__ == "__main__":
    for s in scrape_subconflicts(2026):
        print(f"{s['start']}-{s['end']:<5} {s['killed']:>7,}  place={s['place_label']}  {s['name']}")
