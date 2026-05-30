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
# Filenames: A_RES_<sess>_<num>[-<docid>]E.xml or A_RES_<sess>_<num>_E.xml,
# where sess may be a number, "ES-11", "S-32", etc. (e.g. A_RES_76_59-2118513E.xml).
_FILE = re.compile(r"^A_RES_(.+?)_([0-9][0-9A-Za-z ]*?)(?:[-_]\d{5,})?_?E\.xml$")

# Only the resolution body counts. The Akoma Ntoso <meta> section embeds the
# full sponsor / member-state voting lists (every country appears), which would
# make a country match almost every resolution — so we read text strictly from
# <preamble> (the "Condemning ..." recitals) and <mainBody> (operative text).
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


def _symbol(filename):
    m = _FILE.match(filename)
    if not m:
        return None
    return f"A/RES/{m.group(1)}/{m.group(2).strip()}"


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
