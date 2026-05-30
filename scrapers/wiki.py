"""Shared MediaWiki HTTP helpers.

Wikipedia's API returns empty responses without a descriptive User-Agent, so
every request goes through this session.
"""

import time

import requests

API = "https://en.wikipedia.org/w/api.php"
USER_AGENT = "UN-graphs/0.1 (anders.hovmoller@dryft.se)"

_session = requests.Session()
_session.headers["User-Agent"] = USER_AGENT


def api_get(params):
    """GET the MediaWiki API as JSON. Sleeps briefly to stay polite."""
    params = {**params, "format": "json"}
    resp = _session.get(API, params=params, timeout=30)
    resp.raise_for_status()
    time.sleep(0.3)
    return resp.json()
