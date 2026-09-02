"""UN General Assembly condemnations, from the actual resolution texts.

Source: the UN Department for General Assembly and Conference Management
(DGACM) "gText" project, which publishes GA resolutions as machine-readable
Akoma Ntoso XML on GitHub. Coverage is sessions 74-80 (2019-2026) plus the
emergency special sessions (e.g. ES-11 on Ukraine).

https://github.com/UNxml/GAresolutions
"""

import re
import tarfile
import xml.etree.ElementTree as ET

from sources import cached_download, match_country

TAR_URL = "https://github.com/UNxml/GAresolutions/archive/refs/heads/main.tar.gz"
TAR_NAME = "ga-resolutions.tar.gz"
SOURCE_URL = "https://github.com/UNxml/GAresolutions"

_WS = re.compile(r"\s+")
_DATE = re.compile(rb'date="(\d{4})-\d\d-\d\d"')
_BODY_TAGS = {"preamble", "mainBody"}


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _to_text(xml_bytes):
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return ""
    parts = [
        "".join(el.itertext()) for el in root.iter() if _local(el.tag) in _BODY_TAGS
    ]
    return _WS.sub(" ", " ".join(parts))


# gText filenames are not uniform. Across the repo the shapes are:
#   A_RES_77_126-2228505E.xml   the common case: session, number, document id
#   75_100_E.xml                a whole session published without the A_RES_ prefix
#   A_RES_77_290-E.xml          no document id
#   A_RES_ES-11_4_2223239E.xml  emergency/special sessions; '_' before the id
#   A_RES_76_84 B-2118640E.xml  a lettered part: " B", "245B", "251_B", "101A-B"
#   A_RES_76_16_reissue.xml     a reissue, sometimes with no language marker
#   75_274_F.xml                another language, in the English directory
# The number and the language marker are pulled off the right-hand end, because
# a trailing "_E" is otherwise indistinguishable from a lettered part.
_STEM = re.compile(r"(.+?)(?:[-_][Rr]eissue)?\.xml$", re.I)
_LANG = re.compile(r"[-_]?E$")
_DOCID = re.compile(r"[-_]\d{5,}$")
_PARTS = re.compile(
    r"^(?:A_RES_)?(\d+|(?:ES|S)-\d+)_(\d+)((?:[ _]?[A-Z](?:-?[A-Z])?)?)$"
)


def _symbol(filename):
    """A/RES/<session>/<number> for an English GA resolution, or None."""
    m = _STEM.match(filename)
    if not m:
        return None
    stem = m.group(1)
    lang = _LANG.search(stem)
    if lang:
        stem = stem[: lang.start()]
    elif re.search(r"[-_][A-Za-z]$", stem):
        return None  # a language marker other than English (75_274_F.xml)
    stem = _DOCID.sub("", stem)
    m = _PARTS.match(stem)
    if not m:
        return None
    sess, num, part = m.group(1), m.group(2), m.group(3).strip(" _")
    part = re.sub(r"^([A-Z])([A-Z])$", r"\1-\2", part)  # "AB" -> "A-B"
    return f"A/RES/{sess}/{num}" + (f" {part}" if part else "")


def load_entries():
    """(year, body text, symbol) for every English GA resolution in the repo."""
    path = cached_download(TAR_URL, TAR_NAME)
    entries = []
    with tarfile.open(path, "r:gz") as tar:
        for member in tar.getmembers():
            name = member.name
            if member.isfile() and "/English/" in name and name.lower().endswith(".xml"):
                symbol = _symbol(name.split("/")[-1])
                if symbol is None:
                    continue
                f = tar.extractfile(member)
                if f is not None:
                    raw = f.read()
                    m = _DATE.search(raw)
                    year = int(m.group(1)) if m else None
                    entries.append((year, _to_text(raw), symbol))
    return entries


if __name__ == "__main__":
    import sys

    entries = load_entries()
    print(f"GA corpus: {len(entries)} resolutions")
    for c in sys.argv[1:] or ["Ukraine", "Syria", "Israel", "Myanmar"]:
        print(f"{c}: {len(match_country(entries, c))}")
