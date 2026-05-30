"""UN Commission on Human Rights resolution full text — the body that preceded
the Human Rights Council (it sat 1946-2006; the HRC replaced it in June 2006).

The Commission was the UN's main venue for country-specific condemnations before
2006 (Cuba, Iran, Iraq, Myanmar, Sudan, the DRC, Belarus, Israel, …), so it
fills the pre-HRC gap on the human-rights side.

Source: OHCHR hosts each resolution as a Word .doc at a predictable URL,
  https://ap.ohchr.org/documents/E/CHR/resolutions/E-CN_4-RES-<year>-<num>.doc
Coverage with this YYYY/NN numbering runs 1993-2005. Each .doc is fetched once,
converted to text with macOS `textutil`, and cached under .cache/chr_docs/.

Symbols: E/CN.4/RES/<year>/<num>.
"""

import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from sources import CACHE, USER_AGENT

SOURCE_URL = "https://ap.ohchr.org/documents/sysdint.aspx"
CACHE_DIR = os.path.join(CACHE, "chr_docs")

# The E/CN.4/RES/YYYY/NN numbering is hosted for 1993-2005.
YEARS = list(range(1993, 2006))
URL = "https://ap.ohchr.org/documents/E/CHR/resolutions/E-CN_4-RES-{year}-{num}.doc"
BATCH = 12
MAX_NUM = 110
WORKERS = 8


def _cache_paths(year, num):
    stem = os.path.join(CACHE_DIR, f"E_CN4_RES_{year}_{num}")
    return stem + ".txt", stem + ".miss"


def _doc_to_text(doc_bytes):
    with tempfile.NamedTemporaryFile(suffix=".doc", delete=False) as tmp:
        tmp.write(doc_bytes)
        path = tmp.name
    try:
        out = subprocess.run(
            ["textutil", "-convert", "txt", "-stdout", path],
            capture_output=True,
            timeout=60,
        )
        return out.stdout.decode("utf-8", "ignore")
    finally:
        os.remove(path)


def _fetch(year, num):
    txt_path, miss_path = _cache_paths(year, num)
    if os.path.exists(txt_path):
        with open(txt_path, encoding="utf-8") as f:
            return f.read()
    if os.path.exists(miss_path):
        return ""
    url = URL.format(year=year, num=num)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
        # OHCHR serves a small HTML error page (not a 404) for missing numbers.
        if not data[:8].startswith(b"\xd0\xcf\x11\xe0"):  # OLE2 .doc magic
            open(miss_path, "w").close()
            return ""
        text = _doc_to_text(data)
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write(text)
        time.sleep(0.1)
        return text
    except urllib.error.HTTPError as e:
        if e.code == 404:
            open(miss_path, "w").close()
            return ""
        return None
    except Exception:
        return None


def load_entries():
    """(year, body text, symbol) for every CHR resolution OHCHR hosts."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    entries = []
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for year in YEARS:
            num = 1
            hits = 0
            while num <= MAX_NUM:
                nums = list(range(num, num + BATCH))
                results = list(pool.map(lambda n: (n, _fetch(year, n)), nums))
                got = [(year, t, f"E/CN.4/RES/{year}/{n}") for n, t in results if t]
                entries.extend(got)
                hits += len(got)
                if all(t == "" for _, t in results):
                    break
                num += BATCH
            if hits:
                print(f"  CHR {year}: {hits} resolutions")
    return entries


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        YEARS = [int(sys.argv[1])]
    entries = load_entries()
    print(f"CHR docs total: {len(entries)} resolutions")
    condemn = [s for _, t, s in entries if "condemn" in t.lower()]
    print(f"  with 'condemn': {len(condemn)}")
