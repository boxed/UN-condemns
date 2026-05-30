"""UN Human Rights Council resolution full text, fetched from docs.un.org and
converted with `pdftotext`. The HRC is a major source of country condemnations
(Syria, Israel, Myanmar, North Korea, Belarus, Eritrea, …) not present in the
Security Council or General Assembly corpora.

Symbols: A/HRC/RES/<session>/<num> for regular sessions 1-58 (2006-2025) and
A/HRC/RES/S-<n>/1.. for the special sessions. Each PDF is fetched once and its
extracted text cached under .cache/hrc_docs/.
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
CACHE_DIR = os.path.join(CACHE, "hrc_docs")

# Regular sessions 1-58 (2006-2025) plus special sessions S-1 .. S-36.
SESSIONS = [str(s) for s in range(1, 59)] + [f"S-{s}" for s in range(1, 37)]
API = "https://documents.un.org/api/symbol/access?s=A/HRC/RES/{sess}/{num}&l=en&t=pdf"
BATCH = 24
MAX_NUM = 60
WORKERS = 8


def _session_year(sess):
    # 3 regular sessions per year from 2006; special sessions: best-effort.
    if isinstance(sess, str) and sess.startswith("S-"):
        # special sessions roughly track the regular calendar; approximate.
        n = int(sess[2:])
        return 2006 + (n - 1) // 3
    return 2006 + (int(sess) - 1) // 3


def _cache_paths(sess, num):
    stem = os.path.join(CACHE_DIR, f"A_HRC_RES_{sess}_{num}")
    return stem + ".txt", stem + ".miss"


def _pdf_to_text(pdf_bytes):
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp.write(pdf_bytes)
        path = tmp.name
    try:
        out = subprocess.run(["pdftotext", "-q", path, "-"], capture_output=True, timeout=60)
        return out.stdout.decode("utf-8", "ignore")
    finally:
        os.remove(path)


def _fetch(sess, num):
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
                got = [(year, t, f"A/HRC/RES/{sess}/{n}") for n, t in results if t]
                entries.extend(got)
                hits += len(got)
                if all(t == "" for _, t in results):
                    break
                num += BATCH
            if hits:
                print(f"  HRC session {sess} ({year}): {hits} resolutions")
    return entries


if __name__ == "__main__":
    import sys
    from sources import match_country  # noqa

    if len(sys.argv) > 1:
        SESSIONS = [sys.argv[1]]
    entries = load_entries()
    print(f"HRC docs total: {len(entries)} resolutions")
