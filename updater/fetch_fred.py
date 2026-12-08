#!/usr/bin/env python3
"""Fetch recent observations from the FRED API and merge them into data.json.

Needs the environment variable FRED_API_KEY (a free key from
https://fred.stlouisfed.org/docs/api/api_key.html, stored as a GitHub secret).

Usage: python3 updater/fetch_fred.py [data.json]
Writes updater/fetched.json, then runs updater/update.py to merge it.
"""
import datetime as dt
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "data.json")
KEY = os.environ.get("FRED_API_KEY", "").strip()

# series id -> how many days back to request
SERIES = {
    # daily market and policy rates
    "SOFR": 45, "EFFR": 45, "RRPONTSYD": 75,
    "DFEDTARL": 45, "DFEDTARU": 45, "IORB": 45, "RRPONTSYAWARD": 45,
    # weekly H.4.1 balance sheet
    "WALCL": 120, "TREAST": 120, "WSHOMCB": 120, "WRESBAL": 120,
    "WCURCIR": 40, "WTREGEN": 40, "WLCFLPCL": 400,
    "MORTGAGE30US": 120, "TLAACBW027SBOG": 120, "TOTLL": 120, "DPSACBW027SBOG": 120,
    # monthly (14+ months so year-over-year inflation can be computed)
    "BOGMBASE": 450, "M2SL": 450, "CPIAUCSL": 450, "PCEPILFE": 450,
    "UNRATE": 450, "FEDFUNDS": 450, "TB3MS": 450, "TOTRESNS": 450,
    # quarterly
    "M2V": 500, "DRSDCILM": 500, "DRTSCILM": 500, "HDTGPDUSQ163N": 800,
}


def fetch(series, days):
    start = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    q = urllib.parse.urlencode({"series_id": series, "api_key": KEY, "file_type": "json", "observation_start": start})
    url = "https://api.stlouisfed.org/fred/series/observations?" + q
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                obs = json.load(r)["observations"]
            return [[o["date"], None if o["value"] in (".", "") else float(o["value"])] for o in obs]
        except Exception as e:  # network hiccup or rate limit: wait and retry
            err = e
            time.sleep(3 * (attempt + 1))
    print(f"WARNING: {series} failed: {err}")
    return None


def main():
    if not KEY:
        sys.exit("FRED_API_KEY is not set. Add it as a repository secret.")
    fetched = {}
    for s, days in SERIES.items():
        rows = fetch(s, days)
        if rows is not None:
            fetched[s] = rows
        time.sleep(0.6)  # stay well under FRED's 120 requests/minute limit
    out = os.path.join(HERE, "fetched.json")
    json.dump(fetched, open(out, "w"))
    print(f"fetched {len(fetched)}/{len(SERIES)} series")
    sys.exit(subprocess.call([sys.executable, os.path.join(HERE, "update.py"), DATA, out]))


if __name__ == "__main__":
    main()
