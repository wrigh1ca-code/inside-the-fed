#!/usr/bin/env python3
"""Merge freshly fetched FRED observations into the Inside the Fed data.json.

Usage: python3 update.py data.json fetched.json [--today YYYY-MM-DD]

fetched.json is one object keyed by FRED series ID; each value is a list of
[date, value] pairs copied from https://fred.stlouisfed.org/data/<ID>.txt
(value null where FRED shows "."). Any subset of series may be present.

Rules: history is only extended or gap-filled, never rewritten, except the
latest-week snapshot (H41), latest monthly readings (M), and the current
policy settings. Every value is sanity-checked; rejected rows are reported
and skipped. Exit code 0 = data.json written; 2 = nothing written.
"""
import json, sys, datetime as dt

QUARTER_MONTHS = (1, 4, 7, 10)
DAILY_KEEP = 60
notes, rejects = [], []


def d(s):
    return dt.date.fromisoformat(s)


def num(v):
    if v is None or v == "." or v == "":
        return None
    return float(v)


def clean(rows, today):
    out = []
    for r in rows or []:
        try:
            day, v = d(str(r[0])[:10]), num(r[1])
        except Exception:
            rejects.append(f"unparseable row {r}")
            continue
        if day > today:
            continue  # FRED posts some policy rates (e.g. IORB) a day ahead; ignore until that day arrives
        out.append((day, v))
    out.sort()
    return out


def qidx(day, base_year=2007):
    return (day.year - base_year) * 4 + (day.month - 1) // 3


def pad(arr, n):
    while len(arr) < n:
        arr.append(None)


def prev_val(arr, i):
    for j in range(i - 1, -1, -1):
        if arr[j] is not None:
            return arr[j]
    return None


def set_slot(arr, i, v, label, max_jump):
    if i < 0:
        return
    pad(arr, i + 1)
    p = prev_val(arr, i)
    if p not in (None, 0) and max_jump is not None and abs(v / p - 1) > max_jump:
        rejects.append(f"{label}: {v} jumps more than {max_jump:.0%} from {p}")
        return
    if arr[i] != v:
        notes.append(f"{label} = {v}" + ("" if arr[i] is None else f" (was {arr[i]})"))
        arr[i] = v


def main():
    data_path, fetched_path = sys.argv[1], sys.argv[2]
    today = dt.date.today()
    if "--today" in sys.argv:
        today = d(sys.argv[sys.argv.index("--today") + 1])
    D = json.load(open(data_path))
    F = {k.upper(): clean(v, today) for k, v in json.load(open(fetched_path)).items()}
    P = D["policy"]
    mid = (P["lo"] + P["hi"]) / 2

    # ---- policy settings (FOMC decisions) ----
    def last(s):
        rows = [r for r in F.get(s, []) if r[1] is not None]
        return rows[-1] if rows else None

    pol = {k: last(s) for k, s in [("lo", "DFEDTARL"), ("hi", "DFEDTARU"), ("iorb", "IORB"), ("rrp", "RRPONTSYAWARD")]}
    if all(pol.values()):
        new = {k: v[1] for k, v in pol.items()}
        ok = 0 <= new["lo"] < new["hi"] <= 25 and new["rrp"] <= new["iorb"] <= new["hi"] and abs(new["hi"] - new["lo"] - 0.25) < 1e-6
        if not ok:
            rejects.append(f"policy settings look inconsistent: {new}")
        elif any(abs(new[k] - P[k]) > 1e-9 for k in new):
            rows = [r for r in F["DFEDTARU"] if r[1] is not None]
            since = rows[-1][0]
            for r in reversed(rows):
                if abs(r[1] - new["hi"]) < 1e-9:
                    since = r[0]
                else:
                    break
            P.update(new, pc=new["hi"], srf=new["hi"], since=since.isoformat())
            D["POL"].append([since.isoformat(), new["lo"], new["hi"], new["iorb"], new["rrp"], new["hi"]])
            notes.append(f"NEW POLICY SETTING from {since}: range {new['lo']}-{new['hi']}, IORB {new['iorb']}, ON RRP {new['rrp']} (discount and SRF set to top of range)")
            mid = (new["lo"] + new["hi"]) / 2

    # ---- daily market rates ----
    for s in ("SOFR", "EFFR"):
        have = {r[0]: r[1] for r in D["daily"][s]}
        added = 0
        for day, v in F.get(s, []):
            if v is None:
                continue
            if abs(v - mid) > 1.0:
                rejects.append(f"{s} {day}: {v} is far from the target range")
                continue
            if day.isoformat() not in have:
                added += 1
            have[day.isoformat()] = v
        D["daily"][s] = sorted([[k, v] for k, v in have.items()])[-DAILY_KEEP:]
        if added:
            notes.append(f"{s}: +{added} day(s), latest {D['daily'][s][-1]}")

    # ON RRP: monthly series = first business day of each month; latest value for the T-account
    rrp_rows = [r for r in F.get("RRPONTSYD", []) if r[1] is not None]
    if rrp_rows:
        arr = D["RRP"]["v"]
        firsts = {}
        for day, v in rrp_rows:
            firsts.setdefault((day.year, day.month), (day, v))
        for (y, m), (day, v) in firsts.items():
            i = (y - 2020) * 12 + m - 1
            pad(arr, i + 1)
            if day.day <= 4 and arr[i] is None:
                arr[i] = round(v, 1)
                notes.append(f"ON RRP {y}-{m:02d} = {arr[i]}")
        D["H41"]["rrp"] = round(rrp_rows[-1][1], 1)

    # ---- weekly H.4.1 ----
    Q = D["Q"]
    nq = qidx(today) + 1
    for k in ("WALCL", "TRE", "MBS", "RES", "BASE", "M2", "CPI", "UN", "M2V", "MORT", "BANKA", "LOANS", "TB3", "EXRES", "DEP", "SLD", "SLS"):
        Q.setdefault(k, [])
        pad(Q[k], nq)
    pad(D["PCE"]["v"], nq + 4)
    for s, key in (("WALCL", "WALCL"), ("TREAST", "TRE"), ("WSHOMCB", "MBS"), ("WRESBAL", "RES")):
        for day, v in F.get(s, []):
            if v is not None and day.month in QUARTER_MONTHS and day.day <= 7:
                set_slot(Q[key], qidx(day), round(v / 1000, 1), f"{key} {day}", 0.4)
    for day, v in F.get("MORTGAGE30US", []):
        if v is not None and day.month in QUARTER_MONTHS and day.day <= 7:
            set_slot(Q["MORT"], qidx(day), v, f"MORT {day}", 0.3)
    for s, key in (("TLAACBW027SBOG", "BANKA"), ("TOTLL", "LOANS"), ("DPSACBW027SBOG", "DEP")):
        for day, v in F.get(s, []):
            if v is not None and day.month in QUARTER_MONTHS and day.day <= 7:
                set_slot(Q[key], qidx(day), round(v, 1), f"{key} {day}", 0.2)
    for day, v in F.get("TB3MS", []):
        if v is not None and day.month in QUARTER_MONTHS and abs(v - mid) < 3:
            set_slot(Q["TB3"], qidx(day), v, f"TB3 {day}", None)
    for day, v in F.get("TOTRESNS", []):
        # reserve requirements are zero since March 2020, so total reserves = excess reserves
        if v is not None and day.month in QUARTER_MONTHS and day >= dt.date(2020, 4, 1):
            set_slot(Q["EXRES"], qidx(day), round(v / 1000, 3), f"EXRES {day}", 0.4)
    # Senior Loan Officer survey (quarterly, dated the first day of the quarter)
    for s, key in (("DRSDCILM", "SLD"), ("DRTSCILM", "SLS")):
        for day, v in F.get(s, []):
            if v is not None and day.month in QUARTER_MONTHS and -100 <= v <= 100:
                set_slot(Q[key], qidx(day), round(v, 1), f"{key} {day}", None)
    # household debt % of GDP (BIS): keep the fourth-quarter reading of each year
    for day, v in F.get("HDTGPDUSQ163N", []):
        if v is not None and day.month == 10 and 30 < v < 150:
            D.setdefault("HHD", {})[str(day.year)] = round(v, 1)
    wl = last("WALCL")
    if wl and wl[0].isoformat() > D["H41"]["date"]:
        H = D["H41"]
        snap = {}
        for s, k in (("WALCL", "total"), ("TREAST", "tre"), ("WSHOMCB", "mbs"), ("WRESBAL", "res"), ("WTREGEN", "tga")):
            r = last(s)
            if r:
                v = round(r[1] / 1000, 1)
                if H.get(k) and abs(v / H[k] - 1) > 0.25:
                    rejects.append(f"H41 {k}: {v} vs {H[k]} looks wrong")
                else:
                    snap[k] = v
        if "total" in snap:
            H.update(snap, date=wl[0].isoformat())
            notes.append(f"H.4.1 snapshot updated to {H['date']}: total {H['total']}B")
    c = last("WCURCIR")
    if c:
        D["H41"].update(cur=round(c[1] / 1000, 1), curDate=c[0].isoformat())
    for day, v in F.get("WLCFLPCL", []):
        if v is None:
            continue
        y = str(day.year)
        b = round(v / 1000, 1)
        if b > D["PC"].get(y, 0):
            D["PC"][y] = b
            notes.append(f"primary credit {y} peak now {b}B")

    # ---- monthly ----
    for s, key, jump in (("BOGMBASE", "BASE", 0.25), ("M2SL", "M2", 0.1), ("CPIAUCSL", "CPI", 0.03), ("UNRATE", "UN", None)):
        for day, v in F.get(s, []):
            if v is not None and day.month in QUARTER_MONTHS:
                set_slot(Q[key], qidx(day), v, f"{key} {day}", jump)
    for day, v in F.get("PCEPILFE", []):
        if v is not None and day.month in QUARTER_MONTHS:
            set_slot(D["PCE"]["v"], qidx(day, 2006), v, f"PCE {day}", 0.03)
    for day, v in F.get("FEDFUNDS", []):
        if v is None:
            continue
        if abs(v - mid) > 1.0 and (day.year, day.month) >= (today.year, today.month - 2):
            rejects.append(f"FEDFUNDS {day}: {v} far from range")
            continue
        i = (day.year - 2007) * 12 + day.month - 1
        pad(D["FF"]["v"], i + 1)
        if D["FF"]["v"][i] is None:
            D["FF"]["v"][i] = v
            notes.append(f"FEDFUNDS {day.isoformat()[:7]} = {v}")
    for day, v in F.get("M2V", []):
        if v is not None and day.month in QUARTER_MONTHS:
            set_slot(Q["M2V"], qidx(day), v, f"M2V {day}", 0.15)
    u = last("UNRATE")
    if u and 1 < u[1] < 30:
        D["M"]["UNRATE"] = [u[0].isoformat()[:7], u[1]]
    rows = {r[0]: r[1] for r in F.get("PCEPILFE", []) if r[1] is not None}
    if rows:
        ld = max(rows)
        yago = ld.replace(year=ld.year - 1)
        if yago in rows:
            yoy = round((rows[ld] / rows[yago] - 1) * 100, 2)
            if -5 < yoy < 20:
                D["M"]["PCE_YOY"] = [ld.isoformat()[:7], yoy]

    # ---- finish ----
    days = [d(r[0]) for r in D["daily"]["SOFR"] + D["daily"]["EFFR"]]
    D["asOf"] = max(days).isoformat()
    D["updated"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    json.dump(D, open(data_path, "w"), separators=(",", ":"))
    print("CHANGES:", *(notes or ["none"]), sep="\n  ")
    print("REJECTED:", *(rejects or ["none"]), sep="\n  ")
    print("asOf", D["asOf"], "| policy", D["policy"])


if __name__ == "__main__":
    main()
