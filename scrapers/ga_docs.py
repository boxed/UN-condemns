"""General Assembly resolution full text for the modern era (regular sessions
~1990-2018), fetched from the UN's own document API at docs.un.org and
converted to text with `pdftotext`.

This fills the gap before the gText XML corpus (2019+). The emergency special
sessions (ES-10 on Palestine, ES-11 on Ukraine) are already covered by gText,
so only regular sessions are fetched here.

Each resolution PDF is fetched once and its extracted text cached under
.cache/ga_docs/, so the (large, one-time) scrape is resumable.
"""

import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from sources import CACHE, USER_AGENT

SOURCE_URL = "https://docs.un.org/"
CACHE_DIR = os.path.join(CACHE, "ga_docs")

# GA session N opens in September of year (1944 + N). Sessions 45-73 cover the
# resolutions adopted from 1990 through 2018; gText takes over from session 74.
SESSIONS = range(45, 74)
API = "https://documents.un.org/api/symbol/access?s=A/RES/{sess}/{num}&l=en&t=pdf"
BATCH = 24
MAX_NUM = 400
WORKERS = 8


def _session_year(sess):
    # Session N opens in September of (1945 + N); most resolutions adopt that year.
    return 1945 + sess


def _cache_paths(sess, num):
    stem = os.path.join(CACHE_DIR, f"A_RES_{sess}_{num}")
    return stem + ".txt", stem + ".miss"


def _pdf_to_text(pdf_bytes):
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp.write(pdf_bytes)
        path = tmp.name
    try:
        out = subprocess.run(
            ["pdftotext", "-q", path, "-"], capture_output=True, timeout=60
        )
        return out.stdout.decode("utf-8", "ignore")
    finally:
        os.remove(path)


def _fetch(sess, num):
    """Return the resolution text, "" if it does not exist, or None on a
    transient error (so it can be retried on a later run)."""
    txt_path, miss_path = _cache_paths(sess, num)
    if os.path.exists(txt_path):
        with open(txt_path, encoding="utf-8") as f:
            return f.read()
    if os.path.exists(miss_path):
        return ""

    url = API.format(sess=sess, num=num)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
        text = _pdf_to_text(data)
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
    os.makedirs(CACHE_DIR, exist_ok=True)
    entries = []
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for sess in SESSIONS:
            year = _session_year(sess)
            num = 1
            hits = 0
            while num <= MAX_NUM:
                nums = list(range(num, num + BATCH))
                results = list(pool.map(lambda n: (n, _fetch(sess, n)), nums))
                got = [(year, t, f"A/RES/{sess}/{n}") for n, t in results if t]
                entries.extend(got)
                hits += len(got)
                # Stop the session once a whole batch comes back empty.
                if all(t == "" for _, t in results):
                    break
                num += BATCH
            print(f"  session {sess} ({year}): {hits} resolutions")
    return entries


if __name__ == "__main__":
    import sys
    from sources import match_country

    # Test a single session: python ga_docs.py 60
    if len(sys.argv) > 1:
        SESSIONS = [int(sys.argv[1])]
    entries = load_entries()
    print(f"GA docs total: {len(entries)} resolutions")
    for c in ["Israel", "Syria", "Myanmar", "Sudan"]:
        print(f"  {c}: {len(match_country(entries, c))}")
