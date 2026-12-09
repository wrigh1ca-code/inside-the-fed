# Maintaining Inside the Fed

A static teaching site about the Federal Reserve, served by GitHub Pages from the `main` branch.

## Files

| File | What it is |
|---|---|
| `index.html` | The whole site: HTML, CSS and JavaScript in one file. Ten views routed by the URL hash (`#home`, `#dual-mandate`, `#conventional`, `#modern`, `#balance-sheet`, `#lender`, `#regulator`, `#structure`, `#laws`, `#people`). Loads Chart.js 4.4.1 from cdnjs. |
| `data.json` | Every data-driven number on the site. The page reads it on load. |
| `updater/fetch_fred.py` | Pulls recent observations from the FRED API (needs `FRED_API_KEY`) and runs `update.py`. |
| `updater/update.py` | Merges fetched rows into `data.json` with sanity checks. Prints CHANGES and REJECTED. |
| `.github/workflows/update-data.yml` | Runs the updater every weekday and commits `data.json` when the data changed. Can also be run by hand from the Actions tab. |

## Daily data refresh

The workflow runs three times each weekday (14:17, 18:17 and 22:17 UTC), because GitHub often starts scheduled runs late; it commits only when the data changed. It needs one repository secret: `FRED_API_KEY` (Settings → Secrets and variables → Actions). If the secret is missing, the run fails with a clear message and the site keeps showing the last good data.

What updates automatically:
- Daily: SOFR, EFFR, ON RRP usage, and the policy settings (target range, IORB, ON RRP rate). The discount rate and standing repo rate are set to the top of the target range, as has been true since March 2020.
- Weekly: the 30-year mortgage rate (Freddie Mac, Thursdays) and the H.4.1 balance sheet: total assets, Treasuries, MBS, reserves, currency, TGA, discount-window lending.
- Monthly and quarterly: monetary base, M2, CPI, core PCE, unemployment, monthly fed funds, M2 velocity.

## data.json layout

- `policy`: current `lo`, `hi`, `iorb`, `rrp`, `pc` (discount rate), `srf`, `since` (date set).
- `POL`: history of settings `[date, lo, hi, iorb, onrrp, discount]`, appended when the FOMC changes rates.
- `Q`: quarterly arrays starting Jan 2007 (values for Jan, Apr, Jul, Oct): `WALCL`, `TRE`, `MBS`, `RES` (weekly series in $ billions, first week of the quarter), `MORT` (30-year mortgage rate, first weekly reading of the quarter), `BANKA` and `LOANS` (commercial bank total assets and loans, $ billions, first week), `TB3` (3-month T-bill, monthly average), `EXRES` (excess reserves, $ trillions: EXCSRESNS through Jan 2020, TOTRESNS after, since requirements are zero), `DEP` (commercial bank deposits, $ billions, first week; DPSACBW027SBOG), `SLD` and `SLS` (Senior Loan Officer survey, business loans to large and middle-market firms: net % reporting stronger demand, DRSDCILM, and net % tightening standards, DRTSCILM), `BASE`, `M2` ($ billions), `CPI`, `UN`, `M2V`.
- `PRE`: fixed pre-2007 readings used by the flow graphic's "Normal times" button (Jan 2003: BOGMBASE, M2SL, M2V, CPIAUCSL). The updater leaves it alone.
- `HHD`: household debt as % of GDP (BIS, HDTGPDUSQ163N), fourth-quarter reading keyed by year.
- `PCE.v`: core PCE index, quarterly, starting Jan 2006.
- `FF.v`: monthly FEDFUNDS from Jan 2007. `RRP.v`: ON RRP on the first business day of each month from Jan 2020.
- `PC`: peak weekly primary credit by year ($ billions).
- `daily.SOFR`, `daily.EFFR`: last 60 business days.
- `H41`: latest weekly balance-sheet snapshot used by the T-account.
- `M`: latest monthly readings (`UNRATE`, `PCE_YOY`).

## Hand-maintained content (not automatic)

- Narrative text, the laws timeline (`LAWS` in index.html) and the people list (`PEOPLE`, `CHAIRS`).
- Phillips curve history before 2007 (`UNJ`, `PCJ` in index.html).
- Band labels on the balance-sheet chart (QE1, QT2, RMP and so on).
- After an FOMC rate change, reread the explanatory text on the Modern policy and Conventional policy pages. The numbers update themselves; the sentences around them may need a tweak.
- When a new Fed chair takes office, add them to `CHAIRS` and `PEOPLE`.
- The Structure page (`#structure`) is all hand-written. Each January, check that the FOMC voter rotation (`voters()` in the structure-page script) still matches the Fed's published list, and reread the independence section when court cases or laws change.
