"""Extract the condemnation context from a UN resolution's text.

The target of a condemnation is stated in the "Condemns ..." / "Condemning ..."
clause, so for LLM classification we don't need the whole document — just the
title-ish opening plus a window around each occurrence of "condemn". This keeps
the text fed to the model small and focused.
"""

import re

_CONDEMN = re.compile(r"condemn", re.I)
_WS = re.compile(r"\s+")
PAD = 320          # chars of context on each side of the verb
MAX_HITS = 6       # cap clauses per resolution
HEAD = 240         # leading chars (title / subject area)


def clauses(text, pattern=_CONDEMN):
    text = _WS.sub(" ", text).strip()
    spans = []
    for m in list(pattern.finditer(text))[:MAX_HITS]:
        spans.append((max(0, m.start() - PAD), min(len(text), m.end() + PAD)))

    # merge overlapping windows
    merged = []
    for s, e in spans:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))

    head = text[:HEAD]
    body = " … ".join(text[s:e] for s, e in merged)
    out = head + " … " + body if head not in body else body
    return out.strip()


if __name__ == "__main__":
    import sys

    sys.path.insert(0, ".")
    import sc_condemnations, ga_condemnations, ga_docs
    from sources import country_matcher

    entries = sc_condemnations.load_entries() + ga_condemnations.load_entries() + ga_docs.load_entries()
    target = sys.argv[1] if len(sys.argv) > 1 else "Mexico"
    m = country_matcher(target)
    shown = 0
    for y, t, s in entries:
        if _CONDEMN.search(t) and m.search(t):
            print(f"\n=== {s} ({y}) ===")
            print(clauses(t)[:700])
            shown += 1
            if shown >= 3:
                break
