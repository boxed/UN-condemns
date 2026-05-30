"""Build data.json: each ongoing armed conflict with its death toll (x axis)
and the UN resolutions that condemn it (y axis).

Condemnation targets are decided by an LLM reading each resolution's
condemnation clauses (see classify.py), across three UN bodies:
  - Security Council (S/RES/...)        sc_condemnations.py
  - General Assembly  (A/RES/...)       ga_condemnations.py + ga_docs.py
  - Human Rights Council (A/HRC/RES/..) hrc_docs.py
plus a softer "deplore / denounce / censure" tier (alt).

Each conflict stores symbol lists; the site filters by symbol prefix for the
SC / GA / HRC / All chamber toggle, by attribution (own country vs party at
fault), and optionally includes the softer-wording tier.

Usage: python scrapers/scrape.py [YYYY-MM-DD]
"""

import datetime
import json
import os
import re
import sys

import arab_israeli
import chr_docs
import classify
import ga_condemnations
import ga_docs
import hrc_docs
import sc_condemnations
from conflicts import SOURCE_URL, scrape_conflicts

OUT = os.path.join(os.path.dirname(__file__), "..", "data.json")

SC_COVER = (1946, 2024)
GA_COVER_START = 1990
# Human-rights coverage spans the Commission (1993-2005) and its successor the
# Human Rights Council (2006-).
HRC_COVER = (1993, 2025)

PALESTINE_DEATHS_URL = "https://en.wikipedia.org/wiki/Casualties_of_the_Israeli%E2%80%93Palestinian_conflict"
PALESTINE_DEATHS = 104701  # cumulative Palestinian deaths since 1948 (lower bound)


def _overlaps(start, end, cover_start, cover_end):
    return start <= cover_end and end >= cover_start


def _by_country(targets):
    """Invert symbol->countries into country->set(symbols)."""
    out = {}
    for sym, countries in targets.items():
        for c in countries:
            out.setdefault(c, set()).add(sym)
    return out


def _window(symbols, entries, start, end, place_pattern):
    """Subset of `symbols` adopted in [start,end] (optionally matching a place
    keyword) — for splitting Israel's condemnations across the Arab–Israeli
    wars."""
    place_re = re.compile(place_pattern, re.I) if place_pattern else None
    out = []
    for sym in symbols:
        year, text = entries.get(sym, (None, ""))
        if year is None or not (start <= year <= end):
            continue
        if place_re is not None and not place_re.search(text):
            continue
        out.append(sym)
    return out


def main():
    generated = sys.argv[1] if len(sys.argv) > 1 else datetime.date.today().isoformat()
    current_year = int(generated[:4])

    conflicts = [c for c in scrape_conflicts() if not c["name"].startswith("Arab–Israeli")]

    print("Loading corpora + verdicts...")
    entries = {}  # symbol -> (year, text), all chambers, for windowing
    for y, t, s in (
        sc_condemnations.load_entries()
        + ga_condemnations.load_entries()
        + ga_docs.load_entries()
        + hrc_docs.load_entries()
        + chr_docs.load_entries()
    ):
        entries[s] = (y, t)

    # state = the country's government/forces are condemned; about = the
    # condemnation concerns the country's situation (any perpetrator); alt =
    # deplore/denounce wording (state-level).
    state = {**classify.load_targets(), **classify.load_hrc_targets(), **classify.load_chr_targets()}
    about = classify.load_about()
    alt = classify.load_alt_targets()
    if not state:
        raise SystemExit("No targets — run classify first.")
    state_by = _by_country(state)
    about_by = _by_country(about)
    alt_by = _by_country(alt)

    # Palestine: condemnations naming Hamas / the PA / Islamic Jihad / the PLO …
    # count as condemnations of the chart country "Palestine".
    pal = classify.palestine_symbols()
    state_by["Palestine"] = set(pal["state"])
    about_by["Palestine"] = set(pal["state"])
    alt_by["Palestine"] = set(pal["alt"])

    # The "uncategorised" re-pass reassigned some resolutions to a specific state.
    # Charted ones fold into that country's situation count; the rest become
    # other-state bars (handled by classify.other_states_by_country).
    chart_countries = set(classify.target_countries()) | {"Palestine"}
    corr_chart_syms = set()
    for name, csyms in classify.corrections_by_state().items():
        if name in chart_countries:
            about_by.setdefault(name, set()).update(csyms)
            corr_chart_syms.update(csyms)
    print(f"  {len(entries)} resolutions; state map {len(state)}, about {len(about)}, alt {len(alt)}")

    def syms(by, country):
        return sorted(by.get(country, set()))

    out = []
    for c in conflicts:
        country = c["country"]
        c["state"] = syms(state_by, country)
        c["about"] = syms(about_by, country)
        c["alt"] = syms(alt_by, country)
        start = c.get("start") or SC_COVER[0]
        c["sc_available"] = _overlaps(start, current_year, *SC_COVER)
        c["ga_available"] = _overlaps(start, current_year, GA_COVER_START, current_year)
        c["hrc_available"] = _overlaps(start, current_year, *HRC_COVER)
        out.append(c)

    # Arab–Israeli wars: window Israel's condemnations by year (+ place keyword).
    israel_state = syms(state_by, "Israel")
    israel_about = syms(about_by, "Israel")
    israel_alt = syms(alt_by, "Israel")
    for s in arab_israeli.scrape_subconflicts(current_year):
        out.append(
            {
                "name": s["name"],
                "country": "Israel",
                "killed": s["killed"],
                "start": s["start"],
                "deaths_url": s["deaths_url"],
                "state": _window(israel_state, entries, s["start"], s["end"], s["place"]),
                "about": _window(israel_about, entries, s["start"], s["end"], s["place"]),
                "alt": _window(israel_alt, entries, s["start"], s["end"], s["place"]),
                "sc_available": _overlaps(s["start"], s["end"], *SC_COVER),
                "ga_available": _overlaps(s["start"], s["end"], GA_COVER_START, current_year),
                "hrc_available": _overlaps(s["start"], s["end"], *HRC_COVER),
            }
        )

    # Palestine: its own dot, deaths = cumulative Palestinian fatalities, and its
    # condemnations = those naming a Palestinian entity (Hamas / PA / PLO / PIJ).
    out.append(
        {
            "name": "Palestine",
            "country": "Palestine",
            "killed": PALESTINE_DEATHS,
            "start": 1948,
            "deaths_url": PALESTINE_DEATHS_URL,
            "state": syms(state_by, "Palestine"),
            "about": syms(about_by, "Palestine"),
            "alt": syms(alt_by, "Palestine"),
            "sc_available": True,
            "ga_available": True,
            "hrc_available": True,
        }
    )

    # Full (un-windowed) per-country totals, for the bar view — so Israel isn't
    # undercounted by being split across its wars.
    country_totals = []
    for country in sorted({c["country"] for c in out}):
        st, ab, al = syms(state_by, country), syms(about_by, country), syms(alt_by, country)
        if st or ab or al:
            country_totals.append(
                {
                    "name": country,
                    "country": country,
                    "killed": 0,
                    "state": st,
                    "about": ab,
                    "alt": al,
                    "sc_available": True,
                    "ga_available": True,
                    "hrc_available": True,
                    "deaths_url": "",
                }
            )

    # "Other" = condemn resolutions tied to no charted country at all (neither
    # state-condemned nor situated in one).
    off_strict, other_alt = classify.off_chart_symbols()
    other_strict = sorted(s for s in off_strict if not about.get(s) and s not in corr_chart_syms)
    other_states = classify.other_states_by_country()
    # The "Other" set, split into ideology / theme buckets.
    other_groups = classify.other_groups(lambda s: entries.get(s, (None, ""))[1])

    # Adoption year per referenced symbol, so the UI can filter by a year range.
    referenced = set(other_strict) | set(other_alt)
    for c in out + country_totals:
        referenced |= set(c.get("state", [])) | set(c.get("about", [])) | set(c.get("alt", []))
    for syms in other_states.values():
        referenced |= set(syms)
    years = {s: entries[s][0] for s in sorted(referenced) if entries.get(s, (None,))[0] is not None}

    payload = {
        "generated": generated,
        "source_deaths": SOURCE_URL,
        "source_sc": sc_condemnations.SOURCE_URL,
        "source_ga": ga_condemnations.SOURCE_URL,
        "source_hrc": hrc_docs.SOURCE_URL,
        "source_chr": chr_docs.SOURCE_URL,
        "coverage": classify.coverage(),
        "other": other_strict,
        "other_alt": other_alt,
        "other_states": other_states,
        "other_groups": other_groups,
        "country_totals": country_totals,
        "years": years,
        "series": classify.series_map(),
        "conflicts": out,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(f"Wrote {len(out)} conflicts to {os.path.relpath(OUT)}")


if __name__ == "__main__":
    main()
