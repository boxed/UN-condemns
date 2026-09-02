"""Classify what each UN resolution that says "condemn" actually condemns, by
reading the condemnation clauses with an LLM.

Unlike a naive "condemn + country co-occur" rule, every resolution containing
"condemn" is classified open-ended into:
  - chart  : chart countries condemned (exact spellings)
  - other  : other states condemned (free-form, e.g. "North Korea")
  - actors : non-state actors condemned (free-form, e.g. "ISIL", "Boko Haram")
An all-empty verdict means the resolution condemns something generic (e.g.
"terrorism in all its forms") with no identifiable target.

Pipeline:
  1. prep   -> batch files of every condemn-resolution's clauses
  2. (LLM over each batch -> verdict_<i>.json {symbol: {chart,other,actors}})
  3. merge  -> targets.json (symbol -> chart countries) + verdicts_full.json
  4. report -> transparent breakdown of where every condemnation goes
"""

import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
import ga_condemnations
import ga_docs
import hrc_docs
import sc_condemnations
from condemn_clauses import clauses

CLASSIFY_DIR = os.path.join(os.path.dirname(__file__), ".cache", "classify")
TARGETS = os.path.join(CLASSIFY_DIR, "targets.json")
FULL = os.path.join(CLASSIFY_DIR, "verdicts_full.json")
ALT_DIR = os.path.join(os.path.dirname(__file__), ".cache", "classify_alt")
ALT_FULL = os.path.join(ALT_DIR, "verdicts_full.json")
HRC_DIR = os.path.join(os.path.dirname(__file__), ".cache", "classify_hrc")
HRC_FULL = os.path.join(HRC_DIR, "verdicts_full.json")
HRC_TARGETS = os.path.join(HRC_DIR, "targets.json")
N_BATCHES = 20

_CONDEMN = re.compile(r"\bcondemn", re.I)
# Stronger condemnation synonyms used when "condemn" itself is absent.
_ALT = re.compile(r"\b(deplor|denounc|censur|deprecat)", re.I)


def target_countries():
    d = json.load(open(os.path.join(os.path.dirname(__file__), "..", "data.json")))
    return sorted({c["country"] for c in d["conflicts"]})


def all_entries():
    return (
        sc_condemnations.load_entries()
        + ga_condemnations.load_entries()
        + ga_docs.load_entries()
    )


def condemn_rows():
    """Every resolution containing 'condemn', with its clauses extracted."""
    rows = []
    for year, text, symbol in all_entries():
        if _CONDEMN.search(text):
            rows.append({"symbol": symbol, "year": year, "text": clauses(text)})
    return rows


def prep():
    os.makedirs(CLASSIFY_DIR, exist_ok=True)
    rows = condemn_rows()
    size = (len(rows) + N_BATCHES - 1) // N_BATCHES
    for i in range(N_BATCHES):
        batch = rows[i * size : (i + 1) * size]
        if batch:
            json.dump(batch, open(os.path.join(CLASSIFY_DIR, f"batch_{i}.json"), "w"), ensure_ascii=False)
    print(f"{len(rows)} condemn-resolutions -> {N_BATCHES} batches in {CLASSIFY_DIR}")


def alt_rows():
    """Resolutions using deplore/denounce/censure but NOT 'condemn'."""
    rows = []
    for year, text, symbol in all_entries():
        if _ALT.search(text) and not _CONDEMN.search(text):
            rows.append({"symbol": symbol, "year": year, "text": clauses(text, _ALT)})
    return rows


def prep_alt():
    os.makedirs(ALT_DIR, exist_ok=True)
    rows = alt_rows()
    size = (len(rows) + N_BATCHES - 1) // N_BATCHES
    for i in range(N_BATCHES):
        batch = rows[i * size : (i + 1) * size]
        if batch:
            json.dump(batch, open(os.path.join(ALT_DIR, f"batch_{i}.json"), "w"), ensure_ascii=False)
    print(f"{len(rows)} alt-wording resolutions -> batches in {ALT_DIR}")


def merge_alt():
    chart_set = set(target_countries())
    v = {}
    for vf in sorted(glob.glob(os.path.join(ALT_DIR, "verdict_*.json"))):
        v.update(json.load(open(vf)))
    full = {}
    for symbol, ver in v.items():
        full[symbol] = {
            "chart": sorted(set(ver.get("chart", [])) & chart_set),
            "other": ver.get("other", []),
            "actors": ver.get("actors", []),
        }
    json.dump(full, open(ALT_FULL, "w"), ensure_ascii=False)
    chart = sum(1 for x in full.values() if x["chart"])
    print(f"alt: merged {len(full)} verdicts; {chart} condemn-grade statements name a chart country")


def hrc_rows():
    """HRC resolutions containing 'condemn', with clauses extracted."""
    rows = []
    for year, text, symbol in hrc_docs.load_entries():
        if _CONDEMN.search(text):
            rows.append({"symbol": symbol, "year": year, "text": clauses(text)})
    return rows


def prep_hrc():
    os.makedirs(HRC_DIR, exist_ok=True)
    rows = hrc_rows()
    n = min(N_BATCHES, max(1, (len(rows) + 49) // 50))
    size = (len(rows) + n - 1) // n
    for i in range(n):
        batch = rows[i * size : (i + 1) * size]
        if batch:
            json.dump(batch, open(os.path.join(HRC_DIR, f"batch_{i}.json"), "w"), ensure_ascii=False)
    print(f"{len(rows)} HRC condemn-resolutions -> {n} batches in {HRC_DIR}")


def merge_hrc():
    chart_set = set(target_countries())
    v = {}
    for vf in sorted(glob.glob(os.path.join(HRC_DIR, "verdict_*.json"))):
        v.update(json.load(open(vf)))
    full, targets = {}, {}
    for symbol, ver in v.items():
        chart = sorted(set(ver.get("chart", [])) & chart_set)
        full[symbol] = {"chart": chart, "other": ver.get("other", []), "actors": ver.get("actors", [])}
        targets[symbol] = chart
    json.dump(full, open(HRC_FULL, "w"), ensure_ascii=False)
    json.dump(targets, open(HRC_TARGETS, "w"), ensure_ascii=False, indent=0)
    chart = sum(1 for x in full.values() if x["chart"])
    print(f"HRC: merged {len(full)} verdicts; {chart} condemn a chart country")


def load_hrc_targets():
    raw = json.load(open(HRC_TARGETS)) if os.path.exists(HRC_TARGETS) else {}
    return strip_false_positives(raw, "state")


# --- Commission on Human Rights (the HRC's pre-2006 predecessor) -------------
CHR_DIR = os.path.join(os.path.dirname(__file__), ".cache", "classify_chr")
CHR_FULL = os.path.join(CHR_DIR, "verdicts_full.json")
CHR_TARGETS = os.path.join(CHR_DIR, "targets.json")


def chr_rows():
    """CHR resolutions containing 'condemn', with clauses extracted."""
    import chr_docs

    rows = []
    for year, text, symbol in chr_docs.load_entries():
        if _CONDEMN.search(text):
            rows.append({"symbol": symbol, "year": year, "text": clauses(text)})
    return rows


def prep_chr():
    os.makedirs(CHR_DIR, exist_ok=True)
    rows = chr_rows()
    n = min(N_BATCHES, max(1, (len(rows) + 49) // 50))
    size = (len(rows) + n - 1) // n
    for i in range(n):
        batch = rows[i * size : (i + 1) * size]
        if batch:
            json.dump(batch, open(os.path.join(CHR_DIR, f"batch_{i}.json"), "w"), ensure_ascii=False)
    print(f"{len(rows)} CHR condemn-resolutions -> {n} batches in {CHR_DIR}")


def merge_chr():
    chart_set = set(target_countries())
    v = {}
    for vf in sorted(glob.glob(os.path.join(CHR_DIR, "verdict_*.json"))):
        v.update(json.load(open(vf)))
    full, targets = {}, {}
    for symbol, ver in v.items():
        chart = sorted(set(ver.get("chart", [])) & chart_set)
        full[symbol] = {"chart": chart, "other": ver.get("other", []), "actors": ver.get("actors", [])}
        targets[symbol] = chart
    json.dump(full, open(CHR_FULL, "w"), ensure_ascii=False)
    json.dump(targets, open(CHR_TARGETS, "w"), ensure_ascii=False, indent=0)
    chart = sum(1 for x in full.values() if x["chart"])
    print(f"CHR: merged {len(full)} verdicts; {chart} condemn a chart country")


def load_chr_targets():
    raw = json.load(open(CHR_TARGETS)) if os.path.exists(CHR_TARGETS) else {}
    return strip_false_positives(raw, "state")


def _load_verdicts():
    v = {}
    for vf in sorted(glob.glob(os.path.join(CLASSIFY_DIR, "verdict_*.json"))):
        v.update(json.load(open(vf)))
    return v


def merge():
    chart_set = set(target_countries())
    verdicts = _load_verdicts()
    targets, full = {}, {}
    for symbol, v in verdicts.items():
        chart = sorted(set(v.get("chart", [])) & chart_set)
        full[symbol] = {
            "chart": chart,
            "other": v.get("other", []),
            "actors": v.get("actors", []),
        }
        targets[symbol] = chart
    json.dump(targets, open(TARGETS, "w"), ensure_ascii=False, indent=0)
    json.dump(full, open(FULL, "w"), ensure_ascii=False)
    print(f"merged {len(verdicts)} verdicts -> targets.json + verdicts_full.json")
    report()


def report():
    full = json.load(open(FULL)) if os.path.exists(FULL) else {}
    n = len(full)
    chart = sum(1 for v in full.values() if v["chart"])
    other = sum(1 for v in full.values() if not v["chart"] and v["other"])
    actors = sum(1 for v in full.values() if not v["chart"] and not v["other"] and v["actors"])
    none = n - chart - other - actors
    print(f"\n=== {n} condemn-resolutions classified ===")
    print(f"  condemn a CHART country : {chart}")
    print(f"  condemn ANOTHER state   : {other}")
    print(f"  condemn a NON-STATE actor: {actors}")
    print(f"  no identifiable target  : {none}")
    from collections import Counter
    oc = Counter(o for v in full.values() if not v["chart"] for o in v["other"])
    ac = Counter(a for v in full.values() if not v["chart"] and not v["other"] for a in v["actors"])
    print("  top other states:", oc.most_common(8))
    print("  top non-state actors:", ac.most_common(8))


def coverage():
    """Summary of where every condemnation resolution's target falls (across the
    Security Council, General Assembly and Human Rights Council), for the
    transparency note in the UI."""
    from collections import Counter

    full = {}
    for path in (FULL, HRC_FULL, CHR_FULL):
        if os.path.exists(path):
            full.update(json.load(open(path)))
    chart = sum(1 for v in full.values() if v["chart"])
    other = sum(1 for v in full.values() if not v["chart"] and v["other"])
    actors = sum(1 for v in full.values() if not v["chart"] and not v["other"] and v["actors"])
    oc = Counter(_canon_other(o) for v in full.values() if not v["chart"] for o in v["other"])
    ac = Counter(a for v in full.values() if not v["chart"] and not v["other"] for a in v["actors"])
    return {
        "total": len(full),
        "chart": chart,
        "other_state": other,
        "non_state": actors,
        "no_target": len(full) - chart - other - actors,
        "top_other_states": oc.most_common(10),
        "top_non_state": ac.most_common(10),
    }


def empty_symbols():
    """Symbols whose verdict named no target at all (candidates for a re-pass)."""
    full = json.load(open(FULL))
    return [s for s, v in full.items() if not v["chart"] and not v["other"] and not v["actors"]]


# ---------------------------------------------------------------------------
# Adjudicated false positives.
#
# The LLM passes are far more accurate than co-occurrence, but their mistakes
# cluster into a handful of shapes, and each shape repeats across a whole annual
# series of resolutions. Every entry below was checked by reading all of the
# document's condemnation clauses. The table lives in code, not in .cache/, so
# it survives a cache wipe and keeps its reasons with it.
#
# The mistake shapes:
#   generic-symmetric  "condemning all acts of violence and terror against
#                      civilians on both sides" blames nobody in particular, so
#                      it is not a condemnation of either party.
#   other-side-only    the only condemnation names the *other* party.
#   state-unnamed      an act is condemned but never attributed to this state.
#   referred           the condemnation is another body's, merely recalled or
#                      noted ("its resolution 111 (1956), which condemned ...").
#   call-to-condemn    someone else is urged to condemn; nothing is condemned.
#   judicial-sense     "condemned" as in sentenced, not censured.
#
# NO_CONDEMNATION holds documents that never condemn in their own voice at all
# (the last three shapes). Those count for nobody — not even "Other", since the
# word "condemn" appearing in a recital is what put them there in the first
# place. WRONG_TARGET holds documents that do condemn, just not this country in
# this scope; they fall through to "Other" if nothing else claims them.

NO_CONDEMNATION = {}
WRONG_TARGET = {}  # (scope, symbol) -> {country: reason}


def _no_cond(reason, *symbols):
    for s in symbols:
        NO_CONDEMNATION[s] = reason


def _wrong(country, scopes, symbols, reason):
    for sc in scopes:
        for s in symbols:
            WRONG_TARGET.setdefault((sc, s), {})[country] = reason


# -- generic-symmetric / other-side-only: the Israeli-Palestinian series -----
# Palestine's state and about lists are the same set (scrape.py builds both
# from palestine_symbols), so an error here counts twice.
_wrong("Palestine", ("state", "about"), [
    "A/RES/57/127", "A/RES/58/99", "A/RES/59/124", "A/RES/60/107", "A/RES/61/119",
    "A/RES/62/109", "A/RES/63/98", "A/RES/64/94", "A/RES/65/105", "A/RES/66/79",
    "A/RES/67/121", "A/RES/68/83", "A/RES/69/93", "A/RES/70/90", "A/RES/71/98",
    "A/RES/72/87",
], "other-side-only: the Israeli-practices series condemns 'all acts of violence "
   "... especially the excessive use of force by the Israeli occupying forces "
   "against Palestinian civilians'. No Palestinian-side act is condemned.")
_wrong("Palestine", ("state", "about"), [
    "A/RES/70/89", "A/RES/71/97", "A/RES/72/86", "A/RES/73/98", "A/RES/76/82",
    "A/RES/77/126", "A/RES/78/78", "A/RES/79/91", "A/RES/80/81",
], "generic-symmetric: in the Israeli-settlements series the only Palestinian-side "
   "hook is the recital 'Condemning acts of violence and terror against civilians "
   "on both sides'; every named act is Israel's.")
_wrong("Palestine", ("state", "about"), [
    "A/RES/57/110", "A/RES/62/83", "A/RES/63/29", "A/RES/64/19", "A/RES/65/16",
    "A/RES/66/17",
], "generic-symmetric: the peaceful-settlement years whose 'both sides' recital "
   "names no Palestinian act. The years that add 'including the suicide bombings' "
   "or 'including the firing of rockets' are kept.")
_wrong("Palestine", ("state", "about"), [
    "E/CN.4/RES/1996/4", "E/CN.4/RES/1997/3", "E/CN.4/RES/1998/3",
    "E/CN.4/RES/1999/7", "E/CN.4/RES/2000/8", "E/CN.4/RES/2001/8",
], "generic-symmetric: 'condemns all acts of terrorism' with no actor and no act "
   "located. The 2002-2004 texts, which condemn 'the indiscriminate terrorist "
   "attacks over the past weeks', are kept.")
_wrong("Palestine", ("state", "about"), [
    "S/RES/332(1973)", "S/RES/347(1974)", "S/RES/1544(2004)", "S/RES/1860(2009)",
    "S/RES/2334(2016)",
], "generic-symmetric: 'all acts of violence' / 'all acts of terrorism'. Where "
   "these resolutions do name a party it is Israel.")

_wrong("Israel", ("state",), [
    "A/RES/64/19", "A/RES/65/16", "A/RES/66/17", "A/RES/67/23", "A/RES/68/15",
    "A/RES/69/23",
], "generic-symmetric: the same 'both sides' recital, read the other way. Israel "
   "is not named as an actor in any condemnation. (67/23-69/23 add 'including the "
   "firing of rockets', which points at the other party.)")
_wrong("Israel", ("state",), [
    "E/CN.4/RES/1996/4", "E/CN.4/RES/1997/3", "E/CN.4/RES/1998/3",
    "E/CN.4/RES/1999/7", "E/CN.4/RES/2000/8", "E/CN.4/RES/2001/8",
    "E/CN.4/RES/2002/7", "E/CN.4/RES/2003/7", "E/CN.4/RES/2004/9",
], "other-side-only: in the Commission series the condemn verb attaches to "
   "terrorism / 'indiscriminate terrorist attacks'. Israeli practices appear under "
   "'Expresses its grave concern at' and 'Calls upon the Government of Israel'.")
_wrong("Israel", ("state",), ["A/RES/73/94", "A/RES/78/73", "A/RES/79/256"],
   "state-unnamed: the UNRWA resolutions condemn the killing of Agency staff and "
   "the destruction of UN installations without naming an actor ('by all sides').")
_wrong("Palestine", ("state", "about"), ["A/RES/79/256"],
   "state-unnamed: same UNRWA resolution, no party named.")
_wrong("Israel", ("state",), ["S/RES/228(1966)"],
   "referred: only reaffirms 'the previous resolutions ... condemning past "
   "incidents of reprisal'; its own verb is Censures — the alt tier, not condemn.")

# -- state-unnamed: the Chemical Weapons Convention resolutions --------------
_wrong("Russia", ("state",), ["A/RES/73/45"],
   "state-unnamed: 'Condemns ... that chemical weapons have since 2012 been used "
   "in Iraq, Malaysia, the Syrian Arab Republic and the United Kingdom' lists "
   "locations, not perpetrators; Russia is never named as the actor.")
_wrong("Syria", ("state",), ["A/RES/68/45", "A/RES/70/41"],
   "state-unnamed: the annual CWC resolutions condemn 'the use of chemical weapons "
   "... by anyone under any circumstances'. Syria is not named as the actor.")

# -- generic-symmetric: all-parties condemnations read as state condemnations -
_wrong("Sudan", ("state",), ["S/RES/1574(2004)", "S/RES/1590(2005)"],
   "generic-symmetric: 'all acts of violence ... by all parties' / 'by all sides "
   "in Darfur'. Kept under `about`.")
_wrong("Sudan", ("state",), ["S/RES/1706(2006)", "S/RES/1881(2009)"],
   "referred: 'Reiterating its condemnation of all violations ... in Darfur' — a "
   "recalled, unattributed condemnation. Kept under `about`.")
_wrong("Philippines", ("state", "about"), ["A/HRC/RES/45/33"],
   "generic-symmetric: the technical-cooperation resolution on the Philippines "
   "deliberately does not condemn the state; 'Condemning all acts of intimidation "
   "and reprisal, both online and offline' is the boilerplate reprisals recital.")

# -- documents that do condemn, but an act in another country ----------------
_wrong("Turkey", ("state",), ["S/RES/2646(2022)"],
   "other-side-only: the own-voice condemnation is of an attack on an UNFICYP "
   "vehicle. The Varosha condemnation is recalled from S/PRST/2021/13 and aimed at "
   "'Turkish and Turkish Cypriot leaders'. S/RES/550 (1984), which does condemn "
   "Turkey by name, is kept.")
_wrong("Turkey", ("about",), ["S/RES/2674(2023)"],
   "other-side-only: condemns 'any attack on UNFICYP and its personnel'; the "
   "situation is Cyprus, not Turkey.")

# -- referred / call-to-condemn / judicial-sense: no condemnation at all -----
_no_cond("referred: 'Noting that the Sub-Commission ... condemned the continuing "
         "violations of human rights in the Islamic Republic of Iran'. The body's "
         "own verbs are Expresses concern / Calls upon.",
         "A/RES/48/145", "A/RES/49/202", "A/RES/50/188",
         "E/CN.4/RES/1993/62", "E/CN.4/RES/1994/73", "E/CN.4/RES/1996/84")
_no_cond("call-to-condemn: 'deeply regrets the failure of the Government to condemn "
         "the bounty offered for the assassination of Mr. Rushdie'.",
         "E/CN.4/RES/1998/80")
_no_cond("judicial-sense: the only occurrence is 'persons condemned in particular "
         "for seeking to meet the Special Rapporteur' — sentenced, not censured.",
         "E/CN.4/RES/1995/72", "E/CN.4/RES/1996/80")
_no_cond("call-to-condemn: 'urges the Government of Myanmar and political leaders "
         "to publicly condemn such discourse'.",
         "A/HRC/RES/28/23")
_no_cond("referred: recalls a Security Council press statement or an earlier "
         "resolution that condemned attacks in Somalia; these texts do not "
         "themselves condemn.",
         "S/RES/885(1993)", "A/RES/57/154", "A/RES/58/115", "A/RES/59/218",
         "A/HRC/RES/54/32")
_no_cond("referred: 'Reaffirms the provisions of its resolution 294 (1971) "
         "condemning the acts of violence and destruction perpetrated since 1963'.",
         "S/RES/302(1971)")
_no_cond("referred: 'recalling the Security Council Press Statement of 6 September "
         "condemning violence in Tripoli'.",
         "S/RES/2434(2018)")
_no_cond("referred: UNFICYP renewals that only recall Presidential Statement "
         "S/PRST/2021/13, 'which condemns the 20 July announcement'.",
         "S/RES/2587(2021)", "S/RES/2618(2022)")
_no_cond("call-to-condemn: the word appears in an obligation imposed on Iraq — 'to "
         "condemn unequivocally and renounce all acts ... of terrorism'.",
         "S/RES/687(1991)")
_no_cond("referred: 'Welcoming recent statements by the Syrian authorities "
         "condemning the violence in coastal and southern regions'.",
         "A/RES/80/224")
_no_cond("referred: only reaffirms 'resolution 111 (1956) ... which condemned "
         "Israel military action'; its own verbs are Deplores / Determines. It "
         "belongs in the alt tier, which the pipeline cannot reach because the "
         "document contains the word 'condemn'.",
         "S/RES/171(1962)")


def strip_false_positives(mapping, scope):
    """Drop adjudicated false positives from a symbol -> countries mapping."""
    out = {}
    for sym, countries in mapping.items():
        if sym in NO_CONDEMNATION:
            continue
        bad = WRONG_TARGET.get((scope, sym), {})
        out[sym] = [c for c in countries if c not in bad]
    return out


def load_targets():
    raw = json.load(open(TARGETS)) if os.path.exists(TARGETS) else {}
    return strip_false_positives(raw, "state")


def load_alt_targets():
    """symbol -> chart countries denounced via deplore/denounce/censure."""
    if not os.path.exists(ALT_FULL):
        return {}
    raw = {s: v["chart"] for s, v in json.load(open(ALT_FULL)).items() if v["chart"]}
    return {s: c for s, c in strip_false_positives(raw, "alt").items() if c}


ABOUT_DIR = os.path.join(os.path.dirname(__file__), ".cache", "classify_about")
ABOUT_FULL = os.path.join(ABOUT_DIR, "about.json")


def _all_condemn_entries():
    return sc_condemnations.load_entries() + ga_condemnations.load_entries() + ga_docs.load_entries() + hrc_docs.load_entries()


def about_rows():
    """Condemn-resolutions that mention >=1 chart country — candidates for the
    'which country's situation is this condemnation about' (location) pass."""
    from sources import country_matcher

    countries = target_countries()
    matchers = {c: country_matcher(c) for c in countries}
    rows = []
    for year, text, symbol in _all_condemn_entries():
        if not _CONDEMN.search(text):
            continue
        mentions = [c for c, m in matchers.items() if m.search(text)]
        if mentions:
            rows.append({"symbol": symbol, "year": year, "mentions": mentions, "text": clauses(text)})
    return rows


def prep_about(n=16):
    os.makedirs(ABOUT_DIR, exist_ok=True)
    rows = about_rows()
    size = (len(rows) + n - 1) // n
    for i in range(n):
        b = rows[i * size : (i + 1) * size]
        if b:
            json.dump(b, open(os.path.join(ABOUT_DIR, f"batch_{i}.json"), "w"), ensure_ascii=False)
    print(f"{len(rows)} condemn-resolutions mentioning a chart country -> {n} batches in {ABOUT_DIR}")


# Manual corrections to the situation pass: {symbol: [countries to REMOVE]}.
# These fix victim/bystander mistags (e.g. UNIFIL/Lebanon renewals and the
# Mombasa attack wrongly tagged as Israel's situation). Durable across re-merges.
ABOUT_CORRECTIONS = os.path.join(ABOUT_DIR, "about_corrections.json")


def merge_about():
    chart_set = set(target_countries())
    drops = json.load(open(ABOUT_CORRECTIONS)) if os.path.exists(ABOUT_CORRECTIONS) else {}
    about = {}
    for vf in sorted(glob.glob(os.path.join(ABOUT_DIR, "verdict_*.json"))):
        for sym, countries in json.load(open(vf)).items():
            keep = (set(countries) & chart_set) - set(drops.get(sym, []))
            about[sym] = sorted(keep)
    json.dump(about, open(ABOUT_FULL, "w"), ensure_ascii=False)
    n = sum(1 for v in about.values() if v)
    print(f"about: merged {len(about)} verdicts ({sum(len(v) for v in drops.values())} corrections); {n} concern a chart country's situation")


# CHR situation/location pass — kept in its own dir so the existing about
# verdicts (SC+GA+HRC) stay cached.
CHR_ABOUT_DIR = os.path.join(os.path.dirname(__file__), ".cache", "classify_chr_about")
CHR_ABOUT_FULL = os.path.join(CHR_ABOUT_DIR, "about.json")


def chr_about_rows():
    from sources import country_matcher
    import chr_docs

    matchers = {c: country_matcher(c) for c in target_countries()}
    rows = []
    for year, text, symbol in chr_docs.load_entries():
        if not _CONDEMN.search(text):
            continue
        mentions = [c for c, m in matchers.items() if m.search(text)]
        if mentions:
            rows.append({"symbol": symbol, "year": year, "mentions": mentions, "text": clauses(text)})
    return rows


def prep_chr_about(n=8):
    os.makedirs(CHR_ABOUT_DIR, exist_ok=True)
    rows = chr_about_rows()
    size = (len(rows) + n - 1) // n
    for i in range(n):
        b = rows[i * size : (i + 1) * size]
        if b:
            json.dump(b, open(os.path.join(CHR_ABOUT_DIR, f"batch_{i}.json"), "w"), ensure_ascii=False)
    print(f"{len(rows)} CHR condemn-resolutions mentioning a chart country -> {n} batches in {CHR_ABOUT_DIR}")


def merge_chr_about():
    chart_set = set(target_countries())
    about = {}
    for vf in sorted(glob.glob(os.path.join(CHR_ABOUT_DIR, "verdict_*.json"))):
        for sym, countries in json.load(open(vf)).items():
            about[sym] = sorted(set(countries) & chart_set)
    json.dump(about, open(CHR_ABOUT_FULL, "w"), ensure_ascii=False)
    n = sum(1 for v in about.values() if v)
    print(f"CHR about: merged {len(about)} verdicts; {n} concern a chart country's situation")


def load_about():
    out = {}
    for path in (ABOUT_FULL, CHR_ABOUT_FULL):
        if os.path.exists(path):
            out.update(json.load(open(path)))
    return strip_false_positives(out, "about")


# Palestinian governing/armed entities — condemnations naming any of these count
# as condemnations of "Palestine" (the chart country), per the project's choice
# to treat Hamas / the PA / Islamic Jihad etc. as Palestine.
_PALESTINE = re.compile(
    r"(Hamas|Palestinian Islamic Jihad|\bPIJ\b|Palestinian Authority|"
    r"Palestine Liberation|\bPLO\b|al[- ]?Aqsa|Popular Front for the Liberation of Palestine|"
    r"\bPFLP\b|State of Palestine|"
    r"Palestinian (?:factions|groups|militants?|armed|security|forces|perpetrators))",
    re.I,
)


def _is_palestinian(name):
    return bool(_PALESTINE.search(name))


# The UN rarely names Hamas/PIJ/PLO; it condemns Palestinian-side violence
# generically ("acts of terrorism", "rocket attacks", "suicide bombings"). So a
# dedicated LLM pass reads every condemn-resolution in the Israeli–Palestinian
# context and flags those condemning Palestinian-side acts.
PAL_DIR = os.path.join(os.path.dirname(__file__), ".cache", "classify_palestine")
PAL_FULL = os.path.join(PAL_DIR, "palestine.json")
_PAL_CTX = re.compile(r"Gaza|Palestin|West Bank|\bIsrael|occupied Arab|Golan|Jerusalem|Hamas|intifada", re.I)


def palestine_rows():
    import chr_docs

    ents = (
        sc_condemnations.load_entries()
        + ga_condemnations.load_entries()
        + ga_docs.load_entries()
        + hrc_docs.load_entries()
        + chr_docs.load_entries()
    )
    rows = []
    for y, t, s in ents:
        if _CONDEMN.search(t) and _PAL_CTX.search(t):
            rows.append({"symbol": s, "year": y, "text": clauses(t)})
    return rows


def prep_palestine(n=10):
    os.makedirs(PAL_DIR, exist_ok=True)
    rows = palestine_rows()
    size = (len(rows) + n - 1) // n
    for i in range(n):
        b = rows[i * size : (i + 1) * size]
        if b:
            json.dump(b, open(os.path.join(PAL_DIR, f"batch_{i}.json"), "w"), ensure_ascii=False)
    print(f"{len(rows)} Israeli–Palestinian condemn-resolutions -> {n} batches in {PAL_DIR}")


def merge_palestine():
    syms = set()
    for vf in sorted(glob.glob(os.path.join(PAL_DIR, "verdict_*.json"))):
        for s, hit in json.load(open(vf)).items():
            if hit:
                syms.add(s)
    json.dump(sorted(syms), open(PAL_FULL, "w"), ensure_ascii=False)
    print(f"Palestine: {len(syms)} resolutions condemn Palestinian-side acts")


def load_palestine_llm():
    return set(json.load(open(PAL_FULL))) if os.path.exists(PAL_FULL) else set()


def palestine_symbols():
    """Resolutions counted as condemning "Palestine": those naming a Palestinian
    entity (Hamas/PA/PLO/PIJ) plus those the LLM flagged as condemning
    Palestinian-side acts (rocket fire, suicide bombings, terrorism)."""
    state, alt = set(load_palestine_llm()), set()
    for path in (FULL, HRC_FULL, CHR_FULL):
        if os.path.exists(path):
            for s, v in json.load(open(path)).items():
                if any(_is_palestinian(x) for x in v.get("other", []) + v.get("actors", [])):
                    state.add(s)
    if os.path.exists(ALT_FULL):
        for s, v in json.load(open(ALT_FULL)).items():
            if any(_is_palestinian(x) for x in v.get("other", []) + v.get("actors", [])):
                alt.add(s)

    def keep(syms, scope):
        return sorted(
            s for s in syms
            if s not in NO_CONDEMNATION
            and "Palestine" not in WRONG_TARGET.get((scope, s), {})
        )

    return {"state": keep(state, "state"), "alt": keep(alt, "alt")}


# Merge naming / spelling variants of the same condemned state so it shows as a
# single bar rather than several. (The former Yugoslavia appears under five
# spellings across the corpora; "Cote d'Ivoire" is just an unaccented dupe.)
_OTHER_ALIASES = {
    "Federal Republic of Yugoslavia": "Yugoslavia (Serbia and Montenegro)",
    "Federal Republic of Yugoslavia (Serbia and Montenegro)": "Yugoslavia (Serbia and Montenegro)",
    "Serbia and Montenegro": "Yugoslavia (Serbia and Montenegro)",
    "Serbia": "Yugoslavia (Serbia and Montenegro)",
    "Yugoslavia": "Yugoslavia (Serbia and Montenegro)",
    "Cote d'Ivoire": "Côte d'Ivoire",
}


def _canon_other(name):
    return _OTHER_ALIASES.get(name, name)


def other_states_by_country():
    """For the bar view: non-charted STATES that are condemned, mapped to their
    resolution symbols (e.g. North Korea, South Africa, Belarus). Palestinian
    entities are excluded — they're folded into the "Palestine" chart country;
    naming variants of the same state are merged."""
    chart = set(target_countries())
    out = {}
    for path in (FULL, HRC_FULL, CHR_FULL):
        if os.path.exists(path):
            for s, v in json.load(open(path)).items():
                for name in v.get("other", []):
                    name = _canon_other(name)
                    if name not in chart and not _is_palestinian(name):
                        out.setdefault(name, set()).add(s)
    # plus states recovered by the "uncategorised" re-pass (non-charted only;
    # charted ones are routed into that country's own count by scrape.py).
    for name, syms in corrections_by_state().items():
        if name not in chart and not _is_palestinian(name):
            out.setdefault(name, set()).update(syms)
    return {k: sorted(v) for k, v in sorted(out.items())}


# Break the catch-all "Other" (condemnations tied to no charted country) into
# meaningful buckets: ideological/armed-group categories from the named actor,
# and theme categories (terrorism, racism, torture, …) from the clause text for
# the many resolutions that condemn a *practice* rather than a party.
_ISLAMIST = {
    "Taliban", "Al-Qaida", "Al-Qaida in the Arabian Peninsula", "AQIM", "ISIL",
    "ISIL (Daesh)", "Al-Shabaab", "Boko Haram", "Al-Nusra Front", "Haqqani Network",
    "Ansar Eddine", "Al Mourabitoune", "MUJAO", "JNIM", "ADF", "Houthis",
    "Arakan Rohingya Salvation Army",
}
_COMMUNIST = {"Khmer Rouge", "PDK", "Communist Party of Nepal (Maoist)", "Shining Path"}

# Ordered most-specific phrase first; broad topic words last. (A resolution is
# labelled by the first pattern that matches its clause text, so specific themes
# must outrank broad ones — e.g. anti-racism "Durban" texts mention the slave
# trade, so Racism must precede Slavery.)
_OTHER_THEMES = [
    (r"vulture fund|unilateral coercive|coercive measures|economic coercion|coercion against (?:developing|countries)|tools of political or economic|use of such measures as a means", "Unilateral coercive measures (sanctions)"),
    (r"internet shutdown|disinformation|information and communications technolog|malicious use of information", "Internet shutdowns & disinformation"),
    (r"holocaust", "Holocaust & genocide denial"),
    (r"albinism", "Attacks on persons with albinism"),
    (r"witchcraft|ritual attack", "Witchcraft-related violence"),
    (r"interference against the [Cc]ourt|against the international criminal court", "Attacks on the ICC"),
    (r"starvation of civilians|denial of humanitarian access|deliberate targeting of civilians|directed against civilians as such|targeting of civilians or other protected", "Targeting civilians & starvation in war"),
    (r"death penalty", "Death penalty"),
    (r"independence of (?:judges|the judiciary|lawyers)|judges, lawyers|judges, prosecutors", "Independence of judges & lawyers"),
    (r"illicit trade in (?:and proliferation of )?arms|small arms and light weapons|natural resources that fuel", "Illicit arms & conflict resources"),
    (r"nuclear war|nuclear threat|nuclear weapon|asphyxiating|bacteriological|chemical weapon|protocol for the prohibition", "Nuclear & WMD threats"),
    (r"mercenar", "Mercenaries"),
    (r"\bpirac|armed robbery at sea", "Piracy"),
    (r"apartheid|bantustan|\bnamibia|southern rhodesia", "Apartheid & colonial rule"),
    (r"human rights defender|promoting and defending human rights|intimidation or reprisal|reprisals against|acts of reprisal", "Human-rights defenders & reprisals"),
    (r"corruption|briber|money[- ]?launder", "Corruption & money laundering"),
    (r"(?:attack|violence|threat|killing|harassment|assault)[^.]{0,60}\bpersonnel\b|attacks against them|diplomatic and consular|attacks on medical|headquarters of the [Uu]nited [Nn]ations|safety and security of (?:humanitarian|United Nations)", "Attacks on UN, aid & diplomatic staff"),
    (r"traffick|smuggling of migrants", "Human trafficking & smuggling"),
    (r"raci|racial discrimination|xenophob|\bDurban\b", "Racism & racial discrimination"),
    (r"slavery|forced labour|servitude", "Slavery & forced labour"),
    (r"enforced disappearance|involuntary disappearance", "Enforced disappearances"),
    (r"summary or arbitrary execution|extrajudicial|arbitrary execution", "Extrajudicial & summary executions"),
    (r"torture", "Torture"),
    (r"religious intoleran|defamation of religion|freedom of religion|religious hatred|religious site", "Religious intolerance"),
    (r"violence against women|against women and girls|female genital|harmful practices.{0,20}women|gender-based violence|domestic violence|rape and abuse of women|sexual exploitation and abuse", "Violence against women"),
    (r"rights of the child|children and armed conflict|sale of children|recruitment.{0,25}child|abduction of children|attacks.{0,30}school|violence against children", "Abuses against children"),
    (r"\brefugee|internally displaced|displaced person", "Refugees & displacement"),
    (r"terroris|violent acts and activities that infringe", "Terrorism (no group named)"),
    (r"hostage", "Hostage-taking"),
    (r"toxic|hazardous|illicit movement", "Toxic-waste dumping"),
    (r"coup|unconstitutional|manipulation of election|tampering with vote", "Coups & unconstitutional power grabs"),
    (r"mass grave|atrociti", "Mass graves & atrocities"),
    (r"\bmine\b|landmine|anti-personnel|explosive remnant", "Landmines"),
]
_OTHER_THEMES = [(re.compile(k, re.I), lab) for k, lab in _OTHER_THEMES]


_GROUP_LABELS = {lab for _, lab in _OTHER_THEMES} | {
    "Islamist / jihadist groups", "Communist / Maoist groups",
    "Rebel, separatist & other armed groups", "Piracy", "Mercenaries",
}

# A second LLM pass over the once-"uncategorised" residual: {symbol: label}, where
# label is a group/theme above, "@<State>" (condemns/concerns that state), or "none".
OTHER_CORR_DIR = os.path.join(os.path.dirname(__file__), ".cache", "classify_other")


def load_other_corrections():
    corr = {}
    for vf in sorted(glob.glob(os.path.join(OTHER_CORR_DIR, "verdict_*.json"))):
        corr.update(json.load(open(vf)))
    return corr


def corrections_by_state():
    """{canonical state name: [symbols]} for "@State" corrections."""
    out = {}
    for s, c in load_other_corrections().items():
        if isinstance(c, str) and c.startswith("@"):
            out.setdefault(_canon_other(c[1:].strip()), set()).add(s)
    return {k: sorted(v) for k, v in out.items()}


def _other_label(verdict, text):
    actors = verdict.get("actors", [])
    if actors:
        if any(a in _ISLAMIST for a in actors):
            return "Islamist / jihadist groups"
        if any(a in _COMMUNIST for a in actors):
            return "Communist / Maoist groups"
        if "pirates" in actors:
            return "Piracy"
        if "mercenaries" in actors:
            return "Mercenaries"
        return "Rebel, separatist & other armed groups"
    body = clauses(text)
    for rx, lab in _OTHER_THEMES:
        if rx.search(body):
            return lab
    return "Other (uncategorised)"


def other_groups(get_text):
    """Split the "Other" set (condemnations with no charted-country target — not
    via state, not via the situation/about pass, and not Palestine) into labelled
    ideology / theme buckets. `get_text(symbol)` supplies the resolution text.
    Returns [(label, [symbols])] sorted by size, descending. Resolutions a second
    pass reassigned to a specific state are routed out (to other_states / a chart
    country) and excluded here."""
    about = load_about()
    pal = set(palestine_symbols()["state"])
    corr = load_other_corrections()
    full = {}
    for path in (FULL, HRC_FULL, CHR_FULL):
        if os.path.exists(path):
            full.update(json.load(open(path)))
    groups = {}
    for s, v in full.items():
        if s in NO_CONDEMNATION:
            continue  # never condemns anything in its own voice
        bad = WRONG_TARGET.get(("state", s), {})
        if [c for c in v["chart"] if c not in bad] or v["other"] or about.get(s) or s in pal:
            continue  # v["other"] -> already a non-charted-state bar
        c = corr.get(s)
        if isinstance(c, str) and c.startswith("@"):
            continue  # reassigned to a state — counted there, not as a group
        label = c if c in _GROUP_LABELS else _other_label(v, get_text(s))
        groups.setdefault(label, []).append(s)
    return sorted(((lab, sorted(syms)) for lab, syms in groups.items()), key=lambda x: -len(x[1]))


SERIES_DIR = os.path.join(os.path.dirname(__file__), ".cache", "series")


def prep_series(thresh=20):
    """Write one input file per counted entity (country / other-state / group)
    with >= `thresh` resolutions, each a list of {symbol, condemn-snippet}, for
    the per-entity LLM series-titling pass. The LLM writes <name>.verdict.json
    ({symbol: canonical series title}); series_map() consumes those."""
    import chr_docs

    data = json.load(open(os.path.join(os.path.dirname(__file__), "..", "data.json")))
    ents = {}
    for c in data["country_totals"]:
        ents[c["country"]] = set(c["state"]) | set(c["about"]) | set(c["alt"])
    for name, syms in data["other_states"].items():
        ents.setdefault("state:" + name, set()).update(syms)
    for name, syms in data["other_groups"]:
        ents.setdefault("grp:" + name, set()).update(syms)

    text = {}
    for y, t, s in (
        sc_condemnations.load_entries()
        + ga_condemnations.load_entries()
        + ga_docs.load_entries()
        + hrc_docs.load_entries()
        + chr_docs.load_entries()
    ):
        text[s] = t

    def snip(s):
        m = re.search(r"(.{0,80}[Cc]ondemn\w*.{0,160})", clauses(text.get(s, "")))
        return re.sub(r"\s+", " ", (m.group(1) if m else clauses(text.get(s, ""))[:200])).strip()

    os.makedirs(SERIES_DIR, exist_ok=True)
    n = 0
    for name, syms in ents.items():
        if len(syms) < thresh:
            continue
        key = re.sub(r"[^A-Za-z0-9]+", "_", name)[:40]
        rows = [{"symbol": s, "text": snip(s)} for s in sorted(syms)]
        json.dump(rows, open(os.path.join(SERIES_DIR, key + ".json"), "w"), ensure_ascii=False)
        n += 1
    print(f"{n} entities (>= {thresh} resolutions) -> series-input files in {SERIES_DIR}")


def series_map():
    """symbol -> canonical series title, so the UI can optionally collapse the
    annual repeats of a recurring resolution into one. Built by the per-entity
    LLM titling pass (verdict files in .cache/series/)."""
    out = {}
    for vf in sorted(glob.glob(os.path.join(SERIES_DIR, "*.verdict.json"))):
        try:
            for sym, title in json.load(open(vf)).items():
                if sym not in out and isinstance(title, str) and title.strip():
                    out[sym] = title.strip()
        except (ValueError, OSError):
            continue
    return out


def off_chart_symbols():
    """(strict, alt) symbol lists of condemnation resolutions whose target is
    NOT a charted country — other states, non-state actors, or no specific
    party. These make up the "Other" category in the chart."""
    pal = set(palestine_symbols()["state"])
    strict = []
    for path in (FULL, HRC_FULL, CHR_FULL):
        if os.path.exists(path):
            for s, v in json.load(open(path)).items():
                if s in NO_CONDEMNATION or s in pal:
                    continue
                bad = WRONG_TARGET.get(("state", s), {})
                if not [c for c in v["chart"] if c not in bad]:
                    strict.append(s)
    pal_alt = set(palestine_symbols()["alt"])
    alt = []
    if os.path.exists(ALT_FULL):
        for s, v in json.load(open(ALT_FULL)).items():
            if s in NO_CONDEMNATION or s in pal_alt:
                continue
            bad = WRONG_TARGET.get(("alt", s), {})
            if not [c for c in v["chart"] if c not in bad]:
                alt.append(s)
    return sorted(set(strict)), sorted(set(alt))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "report"
    {
        "prep": prep,
        "merge": merge,
        "report": report,
        "prep_alt": prep_alt,
        "merge_alt": merge_alt,
        "prep_hrc": prep_hrc,
        "merge_hrc": merge_hrc,
        "prep_chr": prep_chr,
        "merge_chr": merge_chr,
        "prep_about": prep_about,
        "merge_about": merge_about,
        "prep_chr_about": prep_chr_about,
        "merge_chr_about": merge_chr_about,
        "prep_palestine": prep_palestine,
        "merge_palestine": merge_palestine,
        "prep_series": prep_series,
    }[cmd]()
