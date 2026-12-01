"""Did pay-range posting laws change what employers file?

    .venv/bin/python -m pipeline.law_study

Reads   data/work/panel.parquet (from pipeline.panel), or in a clone the committed data/work/law_cells.parquet
        and data/work/law_panel_stats.json
Writes  data/work/law_cells.parquet      filings counted by place, quarter, employer, occupation and worksite count
        data/work/law_panel_stats.json   how worksites were placed and how names group employers
        site/data/laws.json              every number the site shows about the laws
        docs/LAWS.md                     the laws with their sources, the design and the results

Four measurements, each reported whatever it shows. All are descriptive: they say what changed in
the filings around each law, not why.

1. Inside employers, across places. For each law, the same employer filing for the same six-digit
   occupation in the same quarter, in the law's place and in states that never have such a law in the
   data: the gap in each outcome, lined up by quarter relative to the law. The effect is the mean gap
   over the eight quarters from the law on minus the mean over the eight quarters before it.
2. Switches at the law. Employers whose filings in the law's place went from almost never stating a
   range to almost always, starting in the law's quarter, beside the same count for made-up laws in
   states without one, on the same quarters and for the same employers.
3. Switches anywhere. For every quarter, employers whose filings, pooled across all places, made that
   switch for the first time.
4. Employers based in the law's place. Among employers with at least half of their filings there in the
   year before, the share whose pooled filings switched, by quarter.

A change an employer makes in every place at once cancels in measurement 1, which is why 3 and 4 exist.
"""
from __future__ import annotations

import collections
import datetime
import re
from fractions import Fraction
import json
import math
import random
import statistics
from pathlib import Path
from typing import NamedTuple

import pyarrow as pa
import pyarrow.parquet as pq

from .build import tidy_name, without_numbers

ROOT = Path(__file__).resolve().parents[1]
WORK, OUT, DOCS = ROOT / "data/work", ROOT / "site/data", ROOT / "docs"


class Law(NamedTuple):
    name: str
    effective: datetime.date
    citation: str
    source: str
    checked: str   # how the date was checked


TEXT, PAGE = "law text read", "official agency page"
# Laws requiring pay disclosure in covered job postings that leave at least four quarters on each side
# inside the data. Coverage differs: employer-size thresholds, and some laws accept a fixed pay rate.
LAWS = {
    "CO": Law("Colorado", datetime.date(2021, 1, 1), "SB19-085, C.R.S. 8-5-201", "https://cdle.colorado.gov/dlss/equal-pay-for-equal-work-act", PAGE),
    "NYC": Law("New York City", datetime.date(2022, 11, 1), "Local Law 32 of 2022, as amended by Local Law 59 of 2022", "https://www.nyc.gov/site/cchr/media/pay-transparency.page", PAGE),
    "CA": Law("California", datetime.date(2023, 1, 1), "SB 1162, Labor Code 432.3(c)(3)", "https://www.dir.ca.gov/dlse/california_equal_pay_act.htm", PAGE),
    "WA": Law("Washington", datetime.date(2023, 1, 1), "SB 5761, RCW 49.58.110", "https://app.leg.wa.gov/RCW/default.aspx?cite=49.58.110", TEXT),
    "NY": Law("New York State, outside New York City", datetime.date(2023, 9, 17), "Labor Law 194-b", "https://www.nysenate.gov/legislation/laws/LAB/194-B", TEXT),
    "HI": Law("Hawaii", datetime.date(2024, 1, 1), "Act 203 (2023), HRS 378-2.8", "https://data.capitol.hawaii.gov/hrscurrent/Vol07_Ch0346-0398/HRS0378/HRS_0378-0002_0008.htm", TEXT),
    "DC": Law("District of Columbia", datetime.date(2024, 6, 30), "D.C. Law 25-138", "https://code.dccouncil.gov/us/dc/council/laws/25-138", TEXT),
    "MD": Law("Maryland", datetime.date(2024, 10, 1), "HB 649 / SB 525 (2024)", "https://www.labor.maryland.gov/labor/wages/esswagerangefaq.shtml", PAGE),
    "IL": Law("Illinois", datetime.date(2025, 1, 1), "Public Act 103-0539, 820 ILCS 112/10(b-25)", "https://www.ilga.gov/Legislation/publicacts/view/103-0539", TEXT),
    "MN": Law("Minnesota", datetime.date(2025, 1, 1), "Minn. Stat. 181.173", "https://www.revisor.mn.gov/statutes/cite/181.173", TEXT),
    "NJ": Law("New Jersey", datetime.date(2025, 6, 1), "S2310, P.L. 2024 c. 91", "https://www.nj.gov/labor/lwdhome/press/2025/20250530_Salary_Ranges.shtml", PAGE),
    "VT": Law("Vermont", datetime.date(2025, 7, 1), "H.704, Act 155 (2024)", "https://legislature.vermont.gov/Documents/2024/Docs/ACTS/ACT155/ACT155%20As%20Enacted.pdf", TEXT),
}
# Never comparison states: a posting law starting too late in the data to study (MA, VA, ME), a law that
# gives the range only on request or at a hiring stage (CT, NV, RI), or city laws (OH).
OUTSIDE = {"MA", "VA", "ME", "CT", "NV", "RI", "OH"}
NYC_COUNTIES = {"NEW YORK", "KINGS", "QUEENS", "BRONX", "RICHMOND"}
LOCAL_COUNTIES = {("NY", "WESTCHESTER"), ("NY", "ALBANY")}       # local posting laws earlier than the state's
LOCAL_CITIES = {("NY", "Ithaca"), ("NJ", "Jersey City")}
JERSEY_CITY_ZIPS = {f"0{z}" for z in range(7302, 7312)}     # 07302 to 07311


def is_jersey_city(city: str, zip_code: str) -> bool:
    """Jersey City by ZIP code, or by a city name that is a spelling of it ("Jersy City", "Jersey Ctiy", "Jerseycity")."""
    if zip_code[:5] in JERSEY_CITY_ZIPS:
        return True
    key = re.sub(r"[^a-z]", "", city.lower())
    return "jers" in key and not key.startswith("new") and any(t in key for t in ("cit", "ciy", "cty", "ity", "ciry", "ctiy"))
# Used only when a New York filing has no county and its ZIP code does not resolve one.
NYC_CITIES = {"New York", "New York City", "Nyc", "Manhattan", "Brooklyn", "Bronx", "The Bronx", "Queens", "Staten Island",
              "Long Island City", "Flushing", "Jamaica", "Astoria", "Forest Hills", "Elmhurst", "Jackson Heights", "Woodside",
              "Bayside", "Fresh Meadows", "Rego Park", "Ridgewood", "Corona", "Richmond Hill", "Kew Gardens", "Far Rockaway"}
NY_LOCAL_CITIES = {"White Plains", "Yonkers", "New Rochelle", "Mount Vernon", "Armonk", "Purchase", "Tarrytown", "Sleepy Hollow",
                   "Rye", "Rye Brook", "Harrison", "West Harrison", "Valhalla", "Elmsford", "Hawthorne", "Scarsdale", "Ossining",
                   "Peekskill", "Mount Kisco", "Port Chester", "Mamaroneck", "Larchmont", "Eastchester", "Tuckahoe", "Hastings-On-Hudson",
                   "Dobbs Ferry", "Irvington", "Ardsley", "Briarcliff Manor", "Croton-On-Hudson", "Katonah", "Pleasantville",
                   "Chappaqua", "Yorktown Heights", "Thornwood", "Somers", "Bronxville", "Pelham", "Cortlandt Manor",
                   "Albany", "Colonie", "Cohoes", "Watervliet", "Latham", "Loudonville", "Delmar", "Guilderland", "Slingerlands",
                   "Glenmont", "Selkirk", "Menands", "Voorheesville", "Ithaca"}

FIRST_QUARTER = 2019 * 4 + 3        # October to December 2019, the first quarter of fiscal year 2020
# The files hold cases decided by September 30, 2026, so filings received from July 2026 on are incomplete.
LAST_QUARTER = 2026 * 4 + 1         # April to June 2026
PRE, POST = range(-8, 0), range(0, 8)
MIN_QUARTERS = 4                    # quarters needed on each side of a law for an effect
SWITCH_MIN, SWITCH_LOW, SWITCH_HIGH = 15, 0.10, 0.80
OUTCOMES = ("range", "log_wage", "log_markup")
BOOTSTRAP = 500
SEED = 20261126


def quarter(d: datetime.date) -> int:
    return d.year * 4 + (d.month - 1) // 3


def quarter_label(q: int) -> str:
    return f"{q // 4} Q{q % 4 + 1}"


def law_quarter(d: datetime.date) -> int:
    """The first quarter mostly under the law: the quarter of the date if at least half of it is left, else the next."""
    q = quarter(d)
    start, end = datetime.date(q // 4, (q % 4) * 3 + 1, 1), datetime.date((q + 1) // 4, ((q + 1) % 4) * 3 + 1, 1)
    return q if 2 * (end - d).days >= (end - start).days else q + 1


def straddling(d: datetime.date) -> int | None:
    """Quarter relative to the law that holds days on both sides of the law date, or None when the date starts a quarter."""
    q = quarter(d)
    if d == datetime.date(q // 4, (q % 4) * 3 + 1, 1):
        return None
    return q - law_quarter(d)


def place(state: str, county: str, city: str, zip_code: str = "") -> str:
    """The unit a worksite belongs to: a state code, "NYC", "LOCAL" for an earlier local law, or "UNRESOLVED"
    for a New York worksite whose county is unknown and whose city does not settle it."""
    if (state, city) in LOCAL_CITIES or (state == "NJ" and is_jersey_city(city, zip_code)):
        return "LOCAL"
    if state == "NY":
        if county:
            return "NYC" if county in NYC_COUNTIES else "LOCAL" if (state, county) in LOCAL_COUNTIES else "NY"
        return "NYC" if city in NYC_CITIES else "LOCAL" if city in NY_LOCAL_CITIES else "UNRESOLVED"
    if (state, county) in LOCAL_COUNTIES:
        return "LOCAL"
    return state


def is_comparison(p: str) -> bool:
    return p not in LAWS and p not in OUTSIDE and p not in ("LOCAL", "UNRESOLVED")


# ---------- Cells

def build_cells() -> tuple[pa.Table, dict]:
    """Count filings by place, quarter, employer, occupation and single worksite, with the sums each outcome needs."""
    columns = ["received", "state", "county", "zip", "city", "employer", "employer_name", "fein", "soc", "worksites", "wage", "range_filed", "prevailing"]
    batches = lambda: pq.ParquetFile(WORK / "panel.parquet").iter_batches(batch_size=200_000, columns=columns)
    # A missing county is filled from the most common county filed with the same state and ZIP code.
    by_zip = collections.defaultdict(collections.Counter)
    for batch in batches():
        for f in batch.to_pylist():
            if f["county"] and f["zip"]:
                by_zip[(f["state"], f["zip"])][f["county"]] += 1
    zip_county = {k: c.most_common(1)[0][0] for k, c in by_zip.items()}

    cells = collections.defaultdict(lambda: [0, 0, 0.0, 0, 0.0])
    names = collections.defaultdict(collections.Counter)
    feins_of, keys_of = collections.defaultdict(set), collections.defaultdict(set)
    rows_of_key, rows_of_fein = collections.Counter(), collections.Counter()
    stats = collections.Counter()
    public = {}     # normalized employer name -> the same with any long number removed, or a label when nothing else is left
    for batch in batches():
        for f in batch.to_pylist():
            q = quarter(f["received"])
            if not FIRST_QUARTER <= q <= LAST_QUARTER:
                stats["outside_quarters"] += 1
                continue
            county = f["county"]
            if not county and f["state"] == "NY":
                county = zip_county.get((f["state"], f["zip"]), "")
                stats["county_from_zip" if county else "county_missing"] += 1
            unit = place(f["state"], county, f["city"], f["zip"])
            stats[f"place_{unit}"] += unit in ("LOCAL", "UNRESOLVED")
            employer = public.get(f["employer"])
            if employer is None:
                employer = public[f["employer"]] = without_numbers(f["employer"]) or f"NUMBER FILED AS A NAME {sum(v.startswith('NUMBER FILED AS A NAME') for v in public.values()) + 1}"
            c = cells[(unit, q, employer, f["soc"], f["worksites"] == 1)]
            c[0] += 1
            c[1] += f["range_filed"]
            c[2] += math.log(f["wage"])
            if f["prevailing"]:
                c[3] += 1
                c[4] += math.log(f["wage"] / f["prevailing"])
            names[employer][f["employer_name"]] += 1
            stats["filings"] += 1
            if f["fein"]:
                feins_of[f["employer"]].add(f["fein"])
                keys_of[f["fein"]].add(f["employer"])
                rows_of_key[f["employer"]] += 1
                rows_of_fein[f["fein"]] += 1
    split = [k for k, v in feins_of.items() if len(v) > 1]
    merged = [k for k, v in keys_of.items() if len(v) > 1]
    record = {
        "filings": stats["filings"], "outside_quarters": stats["outside_quarters"],
        "new_york_county_from_zip": stats["county_from_zip"], "new_york_county_missing": stats["county_missing"],
        "set_aside_local_law": stats["place_LOCAL"], "set_aside_unresolved_new_york": stats["place_UNRESOLVED"],
        "names_with_several_tax_ids": [len(split), sum(rows_of_key[k] for k in split)],
        "tax_ids_with_several_names": [len(merged), sum(rows_of_fein[k] for k in merged)],
        "filings_with_tax_id": sum(rows_of_key.values()),
    }
    keys = sorted(cells)
    shown = {e: tidy_name(without_numbers(c.most_common(1)[0][0])) or "Number filed as a name" for e, c in names.items()}
    table = pa.table({
        "place": [k[0] for k in keys], "quarter": [k[1] for k in keys], "employer": [k[2] for k in keys], "soc": [k[3] for k in keys],
        "single_worksite": [k[4] for k in keys], "employer_name": pa.array([shown[k[2]] for k in keys]).dictionary_encode(),
        "n": [cells[k][0] for k in keys], "n_range": [cells[k][1] for k in keys], "sum_log_wage": [cells[k][2] for k in keys],
        "n_prevailing": [cells[k][3] for k in keys], "sum_log_markup": [cells[k][4] for k in keys],
    })
    return table, record


def load_cells(table: pa.Table) -> tuple[dict, dict, dict]:
    """(all filings, single-worksite filings only), keyed (place, quarter, employer, soc), and employer display names."""
    every, single, names = {}, {}, {}
    for r in table.to_pylist():
        key, c = (r["place"], r["quarter"], r["employer"], r["soc"]), [r["n"], r["n_range"], r["sum_log_wage"], r["n_prevailing"], r["sum_log_markup"]]
        for target, keep in ((every, True), (single, r["single_worksite"])):
            if keep:
                if key in target:
                    target[key] = [a + b for a, b in zip(target[key], c)]
                else:
                    target[key] = list(c)
        names[r["employer"]] = r["employer_name"]
    return every, single, names


# ---------- Measurement 1: inside employers, across places

def means(c: list) -> dict:
    """Outcome means of a cell [n, n_range, sum_log_wage, n_prevailing, sum_log_markup]; None where undefined."""
    return {"range": c[1] / c[0], "log_wage": c[2] / c[0], "log_markup": c[4] / c[3] if c[3] else None}


def differences(cells: dict, unit: str, comparison: set[str]) -> dict:
    """(employer, occupation) -> quarter -> outcome -> [weighted sum of (unit minus comparison), weight].

    A cell enters when the same employer and occupation has filings in `unit` and in the comparison
    places in the same quarter. Its weight is the smaller of the two filing counts.
    """
    pooled = collections.defaultdict(lambda: [0, 0, 0.0, 0, 0.0])
    for (p, q, employer, soc), c in cells.items():
        if soc and p in comparison:
            agg = pooled[(q, employer, soc)]
            for i, v in enumerate(c):
                agg[i] += v
    out = collections.defaultdict(lambda: collections.defaultdict(lambda: {o: [0.0, 0.0] for o in OUTCOMES}))
    for (p, q, employer, soc), c in cells.items():
        if p != unit or not soc or (q, employer, soc) not in pooled:
            continue
        other = pooled[(q, employer, soc)]
        here, there, weight = means(c), means(other), min(c[0], other[0])
        for o in OUTCOMES:
            if here[o] is not None and there[o] is not None:
                slot = out[(employer, soc)][q][o]
                slot[0] += weight * (here[o] - there[o])
                slot[1] += weight
    return out


def contributions(pairs: dict, law_q: int, outcome: str) -> dict:
    """employer -> (weighted sums by quarter relative to the law, weights by quarter relative to the law)."""
    out = collections.defaultdict(lambda: (collections.Counter(), collections.Counter()))
    for (employer, _), by_q in pairs.items():
        num, den = out[employer]
        for q, by_outcome in by_q.items():
            num[q - law_q] += by_outcome[outcome][0]
            den[q - law_q] += by_outcome[outcome][1]
    return out


def series(contrib: dict, employers=None) -> dict[int, float]:
    """Weighted mean gap by quarter relative to the law, over the employers given (all by default, repeats allowed)."""
    num, den = collections.Counter(), collections.Counter()
    for employer in (contrib if employers is None else employers):
        num.update(contrib[employer][0])
        den.update(contrib[employer][1])
    return {k: num[k] / den[k] for k in sorted(den) if den[k] > 0}


def effect(by_quarter: dict[int, float], drop: int | None = None) -> float | None:
    """Mean over the post quarters minus mean over the pre quarters, leaving out quarter `drop`; None without enough of either."""
    pre = [by_quarter[k] for k in PRE if k in by_quarter and k != drop]
    post = [by_quarter[k] for k in POST if k in by_quarter and k != drop]
    if len(pre) < MIN_QUARTERS or len(post) < MIN_QUARTERS:
        return None
    return statistics.fmean(post) - statistics.fmean(pre)


def interval(contrib: dict, reps: int = BOOTSTRAP, seed: int = SEED) -> list[float] | None:
    """Pointwise 95% interval for the effect, resampling employers with replacement (fixed seed).

    It holds each quarter's shocks to the place fixed, so it describes uncertainty from which employers
    happen to file, not uncertainty about the law.
    """
    employers, rng, draws = sorted(contrib), random.Random(seed), []
    for _ in range(reps):
        e = effect(series(contrib, rng.choices(employers, k=len(employers))))
        if e is not None:
            draws.append(e)
    if len(draws) < reps * 0.9:
        return None
    draws.sort()
    return [draws[int(len(draws) * 0.025)], draws[int(len(draws) * 0.975) - 1]]


def most_influential(contrib: dict) -> tuple[str, float, float | None]:
    """The employer whose removal moves the effect most, its share of the weight in the window, and the effect without it.

    A series is a ratio of sums over employers, so removing one employer subtracts its own sums.
    """
    num, den = collections.Counter(), collections.Counter()
    for n_e, d_e in contrib.values():
        num.update(n_e)
        den.update(d_e)
    base = effect({k: num[k] / den[k] for k in sorted(den) if den[k] > 0})
    in_window = sum(den[k] for k in den if PRE.start <= k < POST.stop)
    best = (None, 0.0, None, -1.0)
    for employer, (n_e, d_e) in contrib.items():
        rest = {k: (num[k] - n_e[k]) / (den[k] - d_e[k]) for k in sorted(den) if den[k] - d_e[k] > 1e-9}
        without = effect(rest)
        if without is not None and abs(without - base) > best[3]:
            share = sum(d_e[k] for k in d_e if PRE.start <= k < POST.stop) / in_window
            best = (employer, share, without, abs(without - base))
    return best[0], best[1], best[2]


def fixed_composition(pairs: dict, law_q: int, outcome: str) -> float | None:
    """The effect among employer-occupation pairs seen both before and after the law: each pair's mean gap after minus
    before, weighted by the smaller of its weights before and after. Unlike the main estimate, the mix cannot change."""
    num = den = 0.0
    for by_q in pairs.values():
        pre = [by_q[q][outcome] for q in by_q if q - law_q in PRE and by_q[q][outcome][1] > 0]
        post = [by_q[q][outcome] for q in by_q if q - law_q in POST and by_q[q][outcome][1] > 0]
        if pre and post:
            w_pre, w_post = sum(w for _, w in pre), sum(w for _, w in post)
            gap = sum(s for s, _ in post) / w_post - sum(s for s, _ in pre) / w_pre
            weight = min(w_pre, w_post)
            num += weight * gap
            den += weight
    return num / den if den else None


def support(pairs: dict, law_q: int) -> dict:
    """Which quarters and employers enter the effect for a law."""
    pre_q, post_q, in_window, pairs_both = set(), set(), set(), 0
    sides = collections.defaultdict(set)
    for (employer, _), by_q in pairs.items():
        pair_sides = set()
        for q, by_outcome in by_q.items():
            k = q - law_q
            if by_outcome["range"][1] <= 0 or not PRE.start <= k < POST.stop:
                continue
            (pre_q if k < 0 else post_q).add(k)
            in_window.add(employer)
            side = "pre" if k < 0 else "post"
            sides[employer].add(side)
            pair_sides.add(side)
        pairs_both += len(pair_sides) == 2
    return {"pre_quarters": len(pre_q), "post_quarters": len(post_q), "employers_in_window": len(in_window),
            "employers_both_sides": sum(len(s) == 2 for s in sides.values()), "pairs_both_sides": pairs_both}


# ---------- Measurements 2 and 3: switches

def by_employer(cells: dict) -> tuple[dict, dict]:
    """place -> employer -> quarter -> [n, n_range], and employer -> quarter -> [n, n_range] over all places."""
    at = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0])))
    total = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
    for (p, q, employer, _), c in cells.items():
        for a in (at[p][employer][q], total[employer][q]):
            a[0] += c[0]
            a[1] += c[1]
    return at, total


def window(d: dict, quarters) -> list[int]:
    return [sum(d[q][0] for q in quarters if q in d), sum(d[q][1] for q in quarters if q in d)]


def switch(d: dict, q0: int) -> int | None:
    """+1 if filings went from almost never stating a range to almost always, starting in quarter q0
    (under 10% in the four quarters before, over 80% in the four from q0 on, and over half in q0 itself);
    -1 for the reverse; 0 for neither; None when there are too few filings on either side to tell."""
    pre, post, first = window(d, range(q0 - 4, q0)), window(d, range(q0, q0 + 4)), window(d, [q0])
    if pre[0] < SWITCH_MIN or post[0] < SWITCH_MIN or not first[0]:
        return None
    before, after, start = pre[1] / pre[0], post[1] / post[0], first[1] / first[0]
    if before < SWITCH_LOW and after > SWITCH_HIGH and start > 0.5:
        return 1
    if before > SWITCH_HIGH and after < SWITCH_LOW and start < 0.5:
        return -1
    return 0


def change(d: dict, q0: int) -> Fraction | None:
    """Range share in the four quarters from q0 minus the four before, as an exact fraction; None with too few filings."""
    pre, post = window(d, range(q0 - 4, q0)), window(d, range(q0, q0 + 4))
    if pre[0] < SWITCH_MIN or post[0] < SWITCH_MIN:
        return None
    return Fraction(post[1], post[0]) - Fraction(pre[1], pre[0])


def switches_at(at: dict, total: dict, unit: str, q0: int) -> dict:
    """Switches in one place at one quarter, with where else each switching employer was filing ranges afterwards."""
    eligible, switched, away, changes = 0, [], 0, []
    for employer, d in at[unit].items():
        s = switch(d, q0)
        if s is None:
            continue
        eligible += 1
        away += s == -1
        changes.append(change(d, q0))
        if s == 1:
            here, everywhere = window(d, range(q0, q0 + 4)), window(total[employer], range(q0, q0 + 4))
            n, r = everywhere[0] - here[0], everywhere[1] - here[1]
            where = ("fewer than 15 filings elsewhere" if n < SWITCH_MIN else "only here" if r / n < 1 - SWITCH_HIGH
                     else "mostly ranges elsewhere too" if r / n > SWITCH_HIGH else "partly elsewhere")
            switched.append((employer, here[0], where))
    return {"eligible": eligible, "to_ranges": len(switched), "away": away, "switched": switched, "changes": changes}


def matched_switches(at: dict, real: list[tuple[str, str, int]], comparison: set[str]) -> dict:
    """For real (employer, place, quarter) observations where the same employer also has enough filings in a
    comparison state that quarter: the switch rate in the law's place, against the same employer's average
    switch rate across those comparison states."""
    n, here, there = 0, 0, 0.0
    for employer, unit, q0 in real:
        others = [switch(at[s][employer], q0) for s in comparison if employer in at[s]]
        others = [o for o in others if o is not None]
        if not others:
            continue
        n += 1
        here += switch(at[unit][employer], q0) == 1
        there += sum(o == 1 for o in others) / len(others)
    return {"observations": n, "rate_here": round(here / n * 100, 2) if n else None, "rate_comparison": round(there / n * 100, 2) if n else None}


# ---------- Measurement 4: employers based in the law's place

def at_risk(total: dict, q0: int) -> dict:
    """Employers whose pooled filings could switch to ranges in q0: enough filings on both sides and a range on
    under 10% in the four quarters before. employer -> (switched, filings in the four quarters before)."""
    out = {}
    for employer, d in total.items():
        s = switch(d, q0)
        if s is not None:
            pre = window(d, range(q0 - 4, q0))
            if pre[1] / pre[0] < SWITCH_LOW:
                out[employer] = (s == 1, pre[0])
    return out


def based_in(at: dict, unit: str, employer: str, q0: int, filings_before: int) -> bool:
    """At least half of the employer's filings in the four quarters before q0 were for worksites in `unit`."""
    return 2 * window(at[unit].get(employer, {}), range(q0 - 4, q0))[0] >= filings_before


def based_switches(at: dict, risk: dict, unit: str) -> list:
    """By quarter: [quarter, switched and at risk among employers based in `unit`, switched and at risk among the rest]."""
    rows = []
    for q0, employers in risk.items():
        here, rest = [0, 0], [0, 0]
        for employer, (switched, before) in employers.items():
            side = here if based_in(at, unit, employer, q0, before) else rest
            side[0] += switched
            side[1] += 1
        rows.append([quarter_label(q0), *here, *rest])
    return rows


def as_far(e: float, pool: list) -> int:
    """How many values in pool are at least as far from zero as e, on e's side."""
    return sum((x >= e) if e >= 0 else (x <= e) for x in pool)


# ---------- Whole study

def study(cells: dict, single: dict, names: dict) -> dict:
    comparison = {p for p, *_ in cells if is_comparison(p)}
    places, placebo = [], {o: [] for o in OUTCOMES}
    at, total = by_employer(cells)
    by_place = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))     # place or "comparison" -> quarter -> [n, n_range]
    for (p, q, _, _), c in cells.items():
        for key in (p, "comparison") if p in comparison else (p,):
            by_place[key][q][0] += c[0]
            by_place[key][q][1] += c[1]
    real_obs, real_by_quarter = [], collections.Counter()
    also_eligible, also_switched = [0], [0]
    raw, raw_without = {}, {}   # unrounded effects, so comparisons with the made-up laws are not distorted by rounding
    # Four decimals are stored, so the one decimal shown on the site and in the document is rounded once, from the same value.
    r2 = lambda v: None if v is None else round(v * 100, 4)
    for unit, law in LAWS.items():
        law_q, pairs = law_quarter(law.effective), differences(cells, unit, comparison)
        single_pairs, drop = differences(single, unit, comparison), straddling(law.effective)
        entry = {"place": unit, "name": law.name, "law_date": law.effective.isoformat(), "law_quarter": quarter_label(law_q),
                 "citation": law.citation, "source": law.source, "checked": law.checked,
                 "employers": len({e for e, _ in pairs}), "support": support(pairs, law_q), "straddling_quarter": drop, "outcomes": {}}
        for o in OUTCOMES:
            contrib = contributions(pairs, law_q, o)
            by_quarter = series(contrib)
            e = effect(by_quarter)
            raw[(unit, o)] = None if e is None else e * 100
            ci = interval(contrib) if e is not None else None
            top, share, without = most_influential(contrib) if e is not None else (None, None, None)
            if o == "range" and without is not None:
                raw_without[unit] = without * 100
            entry["outcomes"][o] = {
                "series": [[k, round(v * 100, 2)] for k, v in by_quarter.items() if -12 <= k <= 12],
                "effect": r2(e), "interval_95": None if ci is None else [round(x * 100, 4) for x in ci],
                "influential": None if top is None else {"employer": names[top], "weight_share": round(share * 100, 1), "effect_without": r2(without)},
                "fixed_composition": r2(fixed_composition(pairs, law_q, o)),
                "single_worksite": r2(effect(series(contributions(single_pairs, law_q, o)))),
                "without_straddling_quarter": r2(effect(by_quarter, drop)) if drop is not None else None,
            }
        s = switches_at(at, total, unit, law_q)
        moved = [c for c in s["changes"] if c is not None]
        entry["switches"] = {"eligible": s["eligible"], "to_ranges": s["to_ranges"], "away": s["away"],
                             "changed_under_10_points": sum(abs(c) < Fraction(1, 10) for c in moved), "rose_10_points_or_more": sum(c >= Fraction(1, 10) for c in moved),
                             "fell_10_points_or_more": sum(c <= -Fraction(1, 10) for c in moved),
                             "where": dict(collections.Counter(w for _, _, w in s["switched"])),
                             "largest": [[names[e], n, w] for e, n, w in sorted(s["switched"], key=lambda x: -x[1])[:8]]}
        entry["_switched"] = s["switched"]
        # Unmatched counts: every filing in the place and in the comparison states, the year before the law and the year from it.
        entry["raw"] = {"before": window(by_place[unit], range(law_q - 4, law_q)), "after": window(by_place[unit], range(law_q, law_q + 4)),
                        "comparison_before": window(by_place["comparison"], range(law_q - 4, law_q)), "comparison_after": window(by_place["comparison"], range(law_q, law_q + 4))}
        for e, _, _ in s["switched"]:
            others = [switch(at[c][e], law_q) for c in comparison if e in at[c]]
            also_eligible[0] += any(o is not None for o in others)
            also_switched[0] += any(o == 1 for o in others)
        real_obs += [(e, unit, law_q) for e in at[unit] if switch(at[unit][e], law_q) is not None]
        real_by_quarter[law_q] += s["eligible"]
        places.append(entry)

    # Made-up laws: each comparison state, at each real law quarter, measured the same ways against the rest.
    law_quarters = sorted({law_quarter(law.effective) for law in LAWS.values()})
    fake_by_quarter = {q: [0, 0] for q in law_quarters}
    fake_moved, made_up = collections.Counter(), []
    for state in sorted(comparison):
        pairs = differences(cells, state, comparison - {state})
        for law_q in law_quarters:
            effects = [effect(series(contributions(pairs, law_q, o))) for o in OUTCOMES]
            effects = [None if e is None else e * 100 for e in effects]
            for o, e in zip(OUTCOMES, effects):
                if e is not None:
                    placebo[o].append(e)
            made_up.append((state, law_q, effects, support(pairs, law_q)["employers_both_sides"]))
            s = switches_at(at, total, state, law_q)
            fake_by_quarter[law_q][0] += s["eligible"]
            fake_by_quarter[law_q][1] += s["to_ranges"]
            fake_moved["changed_under_10_points"] += sum(abs(c) < Fraction(1, 10) for c in s["changes"])
            fake_moved["rose_10_points_or_more"] += sum(c >= Fraction(1, 10) for c in s["changes"])
            fake_moved["fell_10_points_or_more"] += sum(c <= -Fraction(1, 10) for c in s["changes"])
    for p in places:
        law_q = law_quarter(LAWS[p["place"]].effective)
        for i, o in enumerate(OUTCOMES):
            e, pool = raw[(p["place"], o)], placebo[o]
            # The made-up laws on the law's own quarter: the same calendar shocks, without the small states' other dates.
            same = [m[2][i] for m in made_up if m[1] == law_q and m[2][i] is not None]
            p["outcomes"][o]["made_up_as_large"] = None if e is None else round(sum(abs(x) >= abs(e) for x in pool) / len(pool) * 100, 1)
            p["outcomes"][o]["made_up_same_side"] = None if e is None else as_far(e, pool)
            p["outcomes"][o]["same_quarter"] = None if e is None or not same else {
                "n": len(same), "same_side": as_far(e, same), "either_side": sum(abs(x) >= abs(e) for x in same),
                "low": round(min(same), 4), "high": round(max(same), 4)}
            if o == "range" and p["place"] in raw_without and same:
                p["outcomes"][o]["influential"]["same_quarter_same_side_without"] = as_far(raw_without[p["place"]], same)

    real = {k: sum(p["switches"][k] for p in places) for k in ("eligible", "to_ranges", "away")}
    fake = {"eligible": sum(v[0] for v in fake_by_quarter.values()), "to_ranges": sum(v[1] for v in fake_by_quarter.values()), **fake_moved}
    for k in fake_moved:
        real[k] = sum(p["switches"][k] for p in places)
    # The made-up rate, re-weighted to the real laws' mix of quarters.
    standardized = sum(real_by_quarter[q] / real["eligible"] * (fake_by_quarter[q][1] / fake_by_quarter[q][0])
                       for q in law_quarters if real_by_quarter[q] and fake_by_quarter[q][0])

    # Every quarter: employers whose pooled filings make their first sharp switch, each employer counted once.
    quarters = sorted({q for d in total.values() for q in d})
    usable = [q0 for q0 in quarters if q0 - 4 >= quarters[0] and q0 + 3 <= quarters[-1]]
    first_to, first_away = {}, {}
    for employer, d in total.items():
        for q0 in usable:
            s = switch(d, q0)
            if s:                       # each employer's first sharp switch, in either direction, and only that one
                (first_to if s == 1 else first_away)[employer] = q0
                break
    national = []
    for q0 in usable:
        to = [(window(total[e], range(q0, q0 + 4))[0], e) for e, q in first_to.items() if q == q0]
        away = [(window(total[e], range(q0 - 4, q0))[0], e) for e, q in first_away.items() if q == q0]
        national.append([quarter_label(q0), len(to), len(away), sum(n for n, _ in to), sum(n for n, _ in away),
                         [names[e] for _, e in sorted(to, reverse=True)[:4]]])
    pair_volumes = sorted((national[i][3] + national[i + 1][3], national[i][0]) for i in range(len(national) - 1))

    # Employers based in each law's place: their pooled switches by quarter, and their part of the first switches
    # in the law's quarter and the next.
    risk = {q0: at_risk(total, q0) for q0 in usable}
    for p in places:
        unit, law_q = p["place"], law_quarter(LAWS[p["place"]].effective)
        first = [(window(total[e], range(q, q + 4))[0], e, based_in(at, unit, e, q, window(total[e], range(q - 4, q))[0]))
                 for e, q in first_to.items() if q in (law_q, law_q + 1)]
        here = sorted(((n, e) for n, e, based in first if based), reverse=True)
        # Those employers' filings for worksites outside the place, the year before their switch and the year from it: [n, n_range].
        outside = [[0, 0], [0, 0]]
        for _, e in here:
            q = first_to[e]
            for side, quarters_ in zip(outside, (range(q - 4, q), range(q, q + 4))):
                everywhere, inside = window(total[e], quarters_), window(at[unit][e], quarters_)
                side[0] += everywhere[0] - inside[0]
                side[1] += everywhere[1] - inside[1]
        # An employer can meet the rule in two neighboring quarters, so the two quarters' counts can share employers.
        either = {}                     # employer -> the first of the two quarters in which it switched
        for q in (law_q + 1, law_q):
            either.update({e: q for e, (switched, before) in risk.get(q, {}).items() if switched and based_in(at, unit, e, q, before)})
        # One employer at a time: its filings in the comparison states, which never had such a law, in the year from its switch,
        # where there are enough to tell. Other law places are left out, since their own laws could explain a switch there.
        year = {e: [sum(window(at[s].get(e, {}), range(q, q + 4))[i] for s in comparison) for i in (0, 1)] for e, q in either.items()}
        enough = sorted(((window(total[e], range(q, q + 4))[0], e) for e, q in either.items() if year[e][0] >= SWITCH_MIN), reverse=True)
        mostly = [e for _, e in enough if year[e][1] / year[e][0] > SWITCH_HIGH]
        # Those employers together, in the comparison states: [filings, with a range] the year before the switch and the year from it.
        pooled = [[sum(window(at[s].get(e, {}), range(either[e] + a, either[e] + b))[i] for _, e in enough for s in comparison) for i in (0, 1)] for a, b in ((-4, 0), (0, 4))]
        p["based_here"] = {"by_quarter": based_switches(at, risk, unit), "switched_in_either_quarter": len(either),
                           "no_law_states": {"enough_filings": len(enough), "mostly_ranges": len(mostly), "largest": [names[e] for e in mostly[:3]], "before": pooled[0], "after": pooled[1]},
                           "first_switches": {"employers": len(first), "filings": sum(n for n, _, _ in first), "based_here": len(here),
                                              "filings_based_here": sum(n for n, _ in here), "largest_based_here": [names[e] for _, e in here[:4]],
                                              "outside_before": outside[0], "outside_after": outside[1]}}

    # The clearest single case: the largest employer that switched only in a law's place.
    only_here = [(n, e, p) for p in places for e, n, w in p["_switched"] if w == "only here"]
    case = None
    if only_here:
        _, employer, p = max(only_here)
        halves = collections.defaultdict(lambda: [0, 0, 0, 0])
        for q, (n, r) in total[employer].items():
            h = halves[(q // 4, (q % 4) // 2)]
            here = at[p["place"]][employer].get(q, [0, 0])
            h[0] += here[0]; h[1] += here[1]; h[2] += n - here[0]; h[3] += r - here[1]
        case = {"employer": names[employer], "place": p["place"], "place_name": p["name"], "law_date": p["law_date"],
                # [half year, filings in the place, of which with a range, filings elsewhere, of which with a range]
                "halves": [[f"{y} H{h + 1}", *v] for (y, h), v in sorted(halves.items())]}
    for p in places:
        del p["_switched"]

    def spread(values):
        # 2.5th and 97.5th percentiles, interpolated (the inclusive method, as for every quartile on the site).
        cuts = statistics.quantiles(values, n=40, method="inclusive")
        return {"n": len(values), "p2_5": round(cuts[0], 4), "p97_5": round(cuts[-1], 4)}

    return {
        "filings": sum(c[0] for c in cells.values()),
        "quarters": [quarter_label(FIRST_QUARTER), quarter_label(LAST_QUARTER)],
        "comparison_states": sorted(comparison),
        "design": {"pre_quarters": len(PRE), "post_quarters": len(POST), "min_quarters": MIN_QUARTERS, "bootstrap_reps": BOOTSTRAP,
                   "switch_min_filings": SWITCH_MIN, "switch_low": SWITCH_LOW, "switch_high": SWITCH_HIGH},
        "places": places,
        "placebo": {o: spread(v) for o, v in placebo.items()},
        # Every made-up law: [state, quarter, range share, offered wage, wage over prevailing wage, employers on both sides].
        "made_up_laws": [[state, quarter_label(q), *(None if e is None else round(e, 4) for e in effects), n] for state, q, effects, n in made_up],
        "switch_rates": {"real": real, "made_up": fake, "made_up_same_quarters": round(standardized * 100, 2),
                         "same_employer": matched_switches(at, real_obs, comparison),
                         "switchers_with_enough_filings_elsewhere": also_eligible[0], "switchers_also_switching_elsewhere": also_switched[0],
                         "where": dict(sum((collections.Counter(p["switches"]["where"]) for p in places), collections.Counter()))},
        "national": national,
        "national_pairs": {"count": len(pair_volumes), "largest": pair_volumes[-1][1], "median_quarter_volume": statistics.median(r[3] for r in national)},
        "case": case,
    }


# ---------- Document

def write_doc(r: dict, stats: dict, path: Path) -> None:
    one = lambda v: f"{v:+.1f}" if round(v, 1) else "0.0"      # a value that rounds to zero carries no sign, as on the site
    def est(x):
        return "too few quarters" if x["effect"] is None else f"{one(x['effect'])} [{one(x['interval_95'][0])}, {one(x['interval_95'][1])}]" if x["interval_95"] else one(x["effect"])

    def num(v):
        return "–" if v is None else one(v)
    rows, checks, sups, beyond, raws, based = [], [], [], [], [], []
    for p in r["places"]:
        o, s = p["outcomes"], p["support"]
        big = o["range"]["influential"]
        as_large = "–" if o["range"]["made_up_as_large"] is None else f"{o['range']['made_up_as_large']:.1f}%"
        sq = o["range"]["same_quarter"]
        same = "– | –" if not sq else f"{sq['same_side']} of {sq['n']} | {sq['low']:+.1f} to {sq['high']:+.1f}"
        rows.append(f"| {p['name']} | {est(o['range'])} | {same} | {as_large} | {'–' if o['range']['made_up_same_side'] is None else o['range']['made_up_same_side']} | {est(o['log_wage'])} | {est(o['log_markup'])} |")
        if sq and sq["same_side"] == 0:
            line = (f"- {p['name']}: {o['range']['effect']:+.1f} points, beyond all {sq['n']} made-up laws on its quarter, "
                    f"on {s['employers_both_sides']:,} employers seen on both sides.")
            if big and "same_quarter_same_side_without" in big:
                line += f" Without {big['employer']} it is {num(big['effect_without'])}, which {big['same_quarter_same_side_without']} of the {sq['n']} match or pass."
            beyond.append(line)
        share = lambda c: f"{c[1] / c[0]:.1%}"
        w = p["raw"]
        raws.append(f"| {p['name']} | {share(w['before'])} | {share(w['after'])} | {share(w['comparison_before'])} | {share(w['comparison_after'])} | "
                    f"{((w['after'][1] / w['after'][0] - w['before'][1] / w['before'][0]) - (w['comparison_after'][1] / w['comparison_after'][0] - w['comparison_before'][1] / w['comparison_before'][0])) * 100:+.1f} |")
        by_q, fs = {row[0]: row for row in p["based_here"]["by_quarter"]}, p["based_here"]["first_switches"]
        y, q = p["law_quarter"].split(" Q")
        at_law, after_law = by_q.get(p["law_quarter"]), by_q.get(quarter_label(int(y) * 4 + int(q)))
        frac = lambda row: "–" if not row else f"{row[1]} of {row[2]}"
        rest = [row[1] / row[2] for label, row in by_q.items() if row[2] and row is not at_law and row is not after_law]
        based.append(f"| {p['name']} | {frac(at_law)} | {frac(after_law)} | {p['based_here']['switched_in_either_quarter']} | {'–' if not rest else f'{max(rest):.1%}'} | {fs['based_here']} of {fs['employers']} | {fs['filings_based_here']:,} of {fs['filings']:,} |")
        without = "–" if not big else f"{num(big['effect_without'])} (without {big['employer']}, {big['weight_share']:.1f}% of weight)"
        straddle = num(o["range"]["without_straddling_quarter"]) if p["straddling_quarter"] is not None else "no straddling quarter"
        checks.append(f"| {p['name']} | {num(o['range']['effect'])} | {without} | {num(o['range']['fixed_composition'])} | {num(o['range']['single_worksite'])} | {straddle} |")
        sups.append(f"| {p['name']} | {p['law_date']} | {p['law_quarter']} | {s['pre_quarters']} / {s['post_quarters']} | {p['employers']:,} | {s['employers_in_window']:,} | {s['employers_both_sides']:,} | {s['pairs_both_sides']:,} |")
    laws = "\n".join(f"| {p['name']} | {p['law_date']} | {p['citation']} | {p['source']} | {p['checked']} |" for p in r["places"])
    sw = "\n".join(f"| {p['name']} | {p['switches']['eligible']} | {p['switches']['changed_under_10_points']} | {p['switches']['rose_10_points_or_more']} | {p['switches']['to_ranges']} | {p['switches']['away']} | "
                   + ", ".join(f"{k}: {v}" for k, v in sorted(p["switches"]["where"].items())) + " |" for p in r["places"])
    sr = r["switch_rates"]
    real, fake, same = sr["real"], sr["made_up"], sr["same_employer"]
    nat = "\n".join(f"| {q} | {to} ({to_f:,}) | {away} ({away_f:,}) | {', '.join(top)} |" for q, to, away, to_f, away_f, top in r["national"])
    pl = r["placebo"]
    small = sum(m[5] < 100 for m in r["made_up_laws"] if m[2] is not None)
    most = max(r["places"], key=lambda p: p["switches"]["to_ranges"])
    # The place whose own employers switched most in its law's quarter and the next gets the table by quarter.
    lead = max(r["places"], key=lambda p: p["based_here"]["first_switches"]["based_here"])
    lead_rows = "\n".join(f"| {q} | {a} of {b:,} | {a / b if b else 0:.1%} | {c} of {d:,} | {c / d if d else 0:.1%} |" for q, a, b, c, d in lead["based_here"]["by_quarter"])
    lead_out = [lead["based_here"]["first_switches"][k] for k in ("outside_before", "outside_after")]
    lead_each = lead["based_here"]["no_law_states"]
    pct = lambda k, group: f"{group[k] / group['eligible']:.1%}"
    case = r["case"]
    case_rows = "" if not case else "\n".join(f"| {h} | {n} | {'' if not n else f'{s / n:.0%}'} | {m} | {'' if not m else f'{t / m:.0%}'} |" for h, n, s, m, t in case["halves"])
    path.write_text(encoding="utf-8", data=f"""# Pay-range laws in the filings

This file is written by `pipeline/law_study.py` each time the study runs. Its numbers are the study's numbers. Every measurement here is descriptive: it shows what changed in the filings around each law, not why.

## Data

{r['filings']:,} certified, full-time Labor Condition Applications received from {r['quarters'][0]} to {r['quarters'][1]} and decided in fiscal years 2020 to 2026, from the same Department of Labor disclosure files as the rest of the site (`pipeline/panel.py` reads all 28 files; hashes and filter counts by year are in `data/work/panel_sources.json`). The filters match those of the FY2026 build, plus a worksite in a U.S. state or the District of Columbia. Filings received from July 2026 on are left out: the files hold cases decided by September 30, 2026, so that quarter is incomplete. Occupation codes are used only in the six-digit form 00-0000.

Employers are grouped by normalized name in every year, since the files carry no employer tax ID before fiscal year 2024. Where the tax ID exists ({stats['filings_with_tax_id']:,} filings), {stats['names_with_several_tax_ids'][0]:,} normalized names cover more than one tax ID ({stats['names_with_several_tax_ids'][1]:,} filings), and {stats['tax_ids_with_several_names'][0]:,} tax IDs appear under more than one normalized name ({stats['tax_ids_with_several_names'][1]:,} filings). Name grouping therefore both joins and splits some employers.

Outcomes, per filing: whether a wage range is stated (top above bottom); the log of the offered wage (the bottom of any range); the log of the offered wage over the reported prevailing wage. Wage outcomes are reported as log points times 100, close to percent for small values.

## The laws

Each requires pay disclosure in covered job postings: ten states, the District of Columbia and New York City. Coverage differs by law (employer-size thresholds; some accept a fixed pay rate in place of a range), so a single wage in a filing does not by itself mean an employer ignored a law.

| Place | Effective | Law | Source | Checked against |
|---|---|---|---|---|
{laws}

New York City is its own unit, since its law began ten months before New York State's. A New York filing with no county takes the county most often filed with its ZIP code ({stats['new_york_county_from_zip']:,} filings); {stats['new_york_county_missing']:,} still have none, and those in a city that does not settle the question are set aside ({stats['set_aside_unresolved_new_york']:,} filings). Worksites in Westchester and Albany counties, Ithaca and Jersey City, which had local laws earlier than their states, are also set aside ({stats['set_aside_local_law']:,} filings). Comparison states are those with no such law in the data: {", ".join(r["comparison_states"])}. Massachusetts, Virginia and Maine (posting laws too late to study), Connecticut, Nevada and Rhode Island (a range on request or at a hiring stage) and Ohio (city laws) are neither treated nor compared.

A law's first quarter is the quarter of its date when at least half of that quarter is left, otherwise the next. Where a law date falls inside a quarter, that quarter holds filings from both sides of the law; the robustness table drops it.

| Place | Effective | First quarter | Quarters with data, before / after | Employers matched | In the window | On both sides | Employer-occupation pairs on both sides |
|---|---|---|---|---:|---:|---:|---:|
{chr(10).join(sups)}

## 1. Inside employers, across places

For each law, each employer, six-digit occupation code and quarter with filings both in the law's place and in comparison states gives one gap (law place minus comparison states), weighted by the smaller of the two filing counts. Gaps are averaged by quarter relative to the law. The effect is the mean of the eight quarters from the law's first quarter on minus the mean of the eight quarters before; at least {r['design']['min_quarters']} quarters are needed on each side. The employers behind each quarter's gap can change from quarter to quarter; the fixed-mix check below holds them constant.

Intervals are pointwise 95% intervals from {r['design']['bootstrap_reps']} resamples of employers (fixed seed). They hold each quarter's shocks to the place fixed, so they describe which employers happen to file, not uncertainty about the law, and with twelve places and three outcomes some will exclude zero by chance. Made-up laws give a yardstick: each comparison state, measured against the other comparison states at each real law quarter ({pl['range']['n']} made-up effects; `site/data/laws.json` lists each with its state, quarter and employers). Pooled over every state and quarter, the middle 95% of those (interpolated 2.5th and 97.5th percentiles) runs from {pl['range']['p2_5']:+.1f} to {pl['range']['p97_5']:+.1f} points for the range share, {pl['log_wage']['p2_5']:+.1f} to {pl['log_wage']['p97_5']:+.1f} for the offered wage and {pl['log_markup']['p2_5']:+.1f} to {pl['log_markup']['p97_5']:+.1f} for the wage over the prevailing wage. The pooled spread is wide because small states are noisy: {small} of the {pl['range']['n']} made-up laws rest on fewer than 100 employers seen on both sides. So each law is also set beside the made-up laws on its own quarter, which share its calendar. For each law's range-share effect, the table gives how many of those are at least as far from zero on the same side and the span they cover, then the pooled comparison: the share of all made-up effects at least as large in absolute value, and the number at least as far on the same side.

| Place | Range share, points | Same quarter: made-up effects as far on the same side | Same quarter: lowest to highest made-up effect | All quarters: as large either way | All quarters: as far on the same side, of {pl['range']['n']} | Offered wage | Wage over prevailing wage |
|---|---|---:|---|---:|---:|---|---|
{chr(10).join(rows)}

Range-share effects that no made-up law on the same quarter matches:

{chr(10).join(beyond) if beyond else "None."}

Robustness of the range-share effect, in points:

| Place | Effect | Without the most influential employer | Fixed employer-occupation mix | Single-worksite filings only | Without the straddling quarter |
|---|---:|---|---:|---:|---:|
{chr(10).join(checks)}

Unmatched counts, for scale: the share of all filings stating a range in the four quarters before each law's first quarter and the four from it, in the law's place and in the comparison states. Nothing is held fixed here, so a change in who files moves these as much as a change in how they file.

| Place | Year before | Year from the law | Comparison states, year before | Comparison states, year from the law | Difference in differences, points |
|---|---:|---:|---:|---:|---:|
{chr(10).join(raws)}

## 2. Switches at the law

An employer switches when, in a place, at least {r['design']['switch_min_filings']} filings in the four quarters before and after a quarter show a range on under {r['design']['switch_low']:.0%} before and over {r['design']['switch_high']:.0%} after, and over half in that first quarter. "Away" is the reverse. "Enough filings" means at least {r['design']['switch_min_filings']} in the four quarters before the law and in the four from its first quarter, with at least one in that first quarter. For each switching employer, its filings in all other places in the same four quarters: "only here" means ranges on under {1 - r['design']['switch_high']:.0%} of them.

| Place | Employers with enough filings | Range share changed under 10 points | Rose 10 points or more | Switched to ranges | Switched away | Where else |
|---|---:|---:|---:|---:|---:|---|
{sw}

Of the {real['eligible']:,} employer-place pairs with enough filings at the real laws, {real['changed_under_10_points']:,} ({pct('changed_under_10_points', real)}) changed their range share by under ten points, {real['rose_10_points_or_more']} ({pct('rose_10_points_or_more', real)}) rose by ten or more and {real['fell_10_points_or_more']} ({pct('fell_10_points_or_more', real)}) fell by ten or more. At the made-up laws, of {fake['eligible']:,} pairs, {pct('changed_under_10_points', fake)} changed by under ten points, {pct('rose_10_points_or_more', fake)} rose and {pct('fell_10_points_or_more', fake)} fell.

At the real laws, {real['to_ranges']} of {real['eligible']:,} employer-place pairs switched to ranges ({real['to_ranges'] / real['eligible']:.1%}), {most['switches']['to_ranges']} of them in {most['name']}. At the made-up laws, {fake['to_ranges']} of {fake['eligible']:,} did ({fake['to_ranges'] / fake['eligible']:.1%}), or {sr['made_up_same_quarters']:.2f}% after weighting the made-up laws to the real laws' mix of quarters. Of the {real['to_ranges']} switches at the laws, {sr['switchers_with_enough_filings_elsewhere']} were by employers with enough filings in a comparison state that quarter to apply the same rule there, and {sr['switchers_also_switching_elsewhere']} of those switched there too. For the other {real['to_ranges'] - sr['switchers_with_enough_filings_elsewhere']} the filings cannot say. Over all {same['observations']:,} real observations where the same employer also had enough filings in a comparison state that quarter, the switch rate was {same['rate_here']:.2f}% in the law's place and {same['rate_comparison']:.2f}% in the comparison states; that comparison rests on those {sr['switchers_with_enough_filings_elsewhere']} switches.

## 3. Switches anywhere

The same rule applied to all of an employer's filings pooled across every place, for every quarter with four quarters on each side; each employer is counted once, at its first sharp switch in either direction. Pooling cannot say whether an employer switched in every state. In brackets: those employers' filings in the four quarters after the switch (to ranges) or before it (away).

| First quarter | Switched to ranges | Switched away | Largest switching to ranges |
|---|---:|---:|---|
{nat}

Of {r['national_pairs']['count']} pairs of neighboring quarters, the pair with the most filings at employers whose first sharp switch was to ranges starts in {r['national_pairs']['largest']}. A pooled switch means under 10% of an employer's filings across all places stated a range in the four quarters before and over 80% in the four after; some of its filings after the switch can still state a single wage. That pair was picked after looking at this table, so it is a description, not a test.

## 4. Employers based in the law's place

An employer is based in a place, for a given quarter, when at least half of its filings in the four quarters before were for worksites there. It is at risk when its filings pooled across all places meet the filing counts of the switch rule and stated a range on under {r['design']['switch_low']:.0%} of them in those four quarters. For each law: how many at-risk employers based in its place made the pooled switch to ranges in the law's first quarter and in the next, the highest such share in any other quarter, and their part of the first switches counted in measurement 3 for those two quarters. An employer that changes its filings in every state at once cancels in measurement 1 and is counted here. An employer is counted in every quarter where it meets the rule, which can be two neighboring quarters, so the table also gives the number of distinct employers over the law's first quarter and the next.

| Place | Switched in the law's first quarter | In the next quarter | Distinct employers over the two | Highest share in any other quarter | First switches in those two quarters: based here, of all | Their filings in the following year, of all |
|---|---:|---:|---:|---:|---:|---:|
{chr(10).join(based)}

{lead['name']} has the most such switches (largest based there: {', '.join(lead['based_here']['first_switches']['largest_based_here'])}). Those employers did not switch only at home: of their filings for worksites outside {lead['name']}, {lead_out[0][1]:,} of {lead_out[0][0]:,} ({lead_out[0][1] / lead_out[0][0]:.1%}) stated a range in the year before the switch and {lead_out[1][1]:,} of {lead_out[1][0]:,} ({lead_out[1][1] / lead_out[1][0]:.1%}) in the year from it. That figure pools the employers and counts every place outside {lead['name']}, other law places included. One employer at a time, and only in the comparison states, which never had such a law: of the {lead['based_here']['switched_in_either_quarter']} distinct employers that switched over the two quarters, {lead_each['enough_filings']} had at least {r['design']['switch_min_filings']} filings for worksites there in the year from their switch. Together those stated a range on {lead_each['before'][1]:,} of {lead_each['before'][0]:,} such filings ({lead_each['before'][1] / lead_each['before'][0]:.1%}) in the year before and {lead_each['after'][1]:,} of {lead_each['after'][0]:,} ({lead_each['after'][1] / lead_each['after'][0]:.1%}) in the year from the switch, and {lead_each['mostly_ranges']} of them on over {r['design']['switch_high']:.0%}. This counts the share after the switch, not the full switch rule, in those states. By quarter:

| Quarter | Based in {lead['name']}: switched, of those at risk | Share | All other employers: switched, of those at risk | Share |
|---|---:|---:|---:|---:|
{lead_rows}

The split by where an employer is based was made after seeing measurement 3, and the New York City, California and Washington laws began within three months of each other. This describes the filings. It does not show that a law caused the switches.
""" + ("" if not case else f"""
## The clearest single case

The largest employer that switched only in a law's place: {case['employer']}, {case['place_name']}, law effective {case['law_date']}. "Elsewhere" is all other states combined; single states can differ.

| Half year | Filings in {case['place_name']} | With a range | Filings elsewhere | With a range |
|---|---:|---:|---:|---:|
{case_rows}
""") + """
## Limits

1. A Labor Condition Application is not a job posting. The laws govern postings; any change here runs through how employers fill in a federal form.
2. Measurement 1 compares an employer's filings across places. A change an employer makes in every place at once cancels in it. A change in which employers file in a place moves it, and so does a change in where among the comparison states an employer files, since those states are pooled by filing count.
3. Several laws start on January 1, when pay cycles also reset, and California and Washington start on the same day.
4. Employers are grouped by normalized name, which joins some employers and splits others.
5. An application lists worksites, and the study reads the first; remote work covered by a law can be filed under another state.
6. The 2020 to 2021 years include pandemic disruption and rule changes, which overlap the Colorado law.
7. Nothing here estimates what the laws did to pay. That would need payroll or offer data.
""")


def main() -> None:
    if (WORK / "panel.parquet").exists():
        table, stats = build_cells()
        pq.write_table(table, WORK / "law_cells.parquet", compression="zstd")
        json.dump(stats, (WORK / "law_panel_stats.json").open("w"), indent=1)
    else:
        print("data/work/panel.parquet not found; using the committed data/work/law_cells.parquet.")
        table, stats = pq.read_table(WORK / "law_cells.parquet"), json.load((WORK / "law_panel_stats.json").open())
    cells, single, names = load_cells(table)
    result = study(cells, single, names)
    result["placement"] = stats
    OUT.mkdir(parents=True, exist_ok=True)
    json.dump(result, (OUT / "laws.json").open("w"), separators=(",", ":"))
    write_doc(result, stats, DOCS / "LAWS.md")
    for p in result["places"]:
        o = p["outcomes"]["range"]
        print(f'{p["place"]:4} effect {o["effect"]} {o["interval_95"]} as-large {o["made_up_as_large"]}% fixed {o["fixed_composition"]} single {o["single_worksite"]} '
              f'no-straddle {o["without_straddling_quarter"]} influential {o["influential"] and (o["influential"]["employer"], o["influential"]["effect_without"])} support {p["support"]}')
    print("switch rates", result["switch_rates"])
    print("national pairs", result["national_pairs"])
    print("case", result["case"] and result["case"]["employer"])


if __name__ == "__main__":
    main()
