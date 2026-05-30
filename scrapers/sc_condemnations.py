"""UN Security Council condemnations, from the actual resolution texts.

Source: the Corpus of Resolutions: UN Security Council (CR-UNSC), a CC0 dataset
of every SC resolution (1946 - res. 2722, 2024) compiled from the UN Digital
Library. We use its small English plain-text bundle (EN_TXT_BEST).

https://zenodo.org/records/11212056
"""

import re
import zipfile

from sources import cached_download, match_country

ZIP_URL = "https://zenodo.org/api/records/11212056/files/CR-UNSC_2024-05-19_EN_TXT_BEST.zip/content"
ZIP_NAME = "cr-unsc-en-txt.zip"
SOURCE_URL = "https://zenodo.org/records/11212056"

# Filenames look like S_RES_0095_1951_EN_GOLD.txt -> number then year.
_NUM_YEAR = re.compile(r"S_RES_(\d+)_(\d{4})")


def load_entries():
    """(year, full text, symbol) for every SC resolution."""
    path = cached_download(ZIP_URL, ZIP_NAME)
    entries = []
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if not name.lower().endswith(".txt"):
                continue
            m = _NUM_YEAR.search(name.split("/")[-1])
            if not m:
                continue
            num, year = int(m.group(1)), int(m.group(2))
            symbol = f"S/RES/{num}({year})"
            entries.append((year, z.read(name).decode("utf-8", "ignore"), symbol))
    return entries


if __name__ == "__main__":
    import sys

    entries = load_entries()
    print(f"SC corpus: {len(entries)} resolutions")
    for c in sys.argv[1:] or ["Syria", "Ukraine", "Israel", "Sudan"]:
        print(f"{c}: {len(match_country(entries, c))}")
