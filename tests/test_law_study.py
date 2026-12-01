"""Known-answer tests for the law study, and a check of the published results against the committed cells."""
import datetime
import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline.law_study import (  # noqa: E402
    by_employer, change, contributions, differences, effect, fixed_composition, law_quarter, matched_switches,
    most_influential, place, quarter, series, straddling, switch,
)

SOC = "15-1252"


def cell(n, n_range, wage=100_000, markup=0.05):
    return [n, n_range, n * math.log(wage), n, n * markup]


def test_law_quarter_is_the_first_quarter_mostly_under_the_law():
    assert law_quarter(datetime.date(2021, 1, 1)) == quarter(datetime.date(2021, 1, 1))      # whole quarter
    assert law_quarter(datetime.date(2022, 11, 1)) == quarter(datetime.date(2022, 10, 1))    # two of three months
    assert law_quarter(datetime.date(2023, 9, 17)) == quarter(datetime.date(2023, 10, 1))    # two weeks left: next
    assert law_quarter(datetime.date(2024, 6, 30)) == quarter(datetime.date(2024, 7, 1))
    assert law_quarter(datetime.date(2025, 6, 1)) == quarter(datetime.date(2025, 7, 1))


def test_straddling_quarter_is_the_one_holding_the_law_date():
    assert straddling(datetime.date(2023, 1, 1)) is None            # the law starts a quarter
    assert straddling(datetime.date(2022, 11, 1)) == 0              # law quarter itself holds October
    assert straddling(datetime.date(2025, 6, 1)) == -1              # the quarter before holds June


def test_place_separates_new_york_city_local_laws_and_unknown_counties():
    assert place("NY", "KINGS", "Brooklyn") == "NYC"
    assert place("NY", "", "Long Island City") == "NYC"
    assert place("NY", "MONROE", "Rochester") == "NY"
    assert place("NY", "WESTCHESTER", "Armonk") == "LOCAL"
    assert place("NY", "", "Yonkers") == "LOCAL"
    assert place("NY", "", "Somewhere") == "UNRESOLVED"              # no county, city does not settle it
    assert place("NJ", "HUDSON", "Jersey City") == "LOCAL"
    assert place("NJ", "", "Jersy City") == place("NJ", "", "Jersey Ctiy") == place("NJ", "", "Pershing Plaza Jersey City") == "LOCAL"
    assert place("NJ", "", "New Jersey", "07310") == "LOCAL"        # by ZIP code when the city field holds the state
    assert place("NJ", "", "Jesey City", "07306") == "LOCAL"        # a spelling the name test misses, caught by ZIP
    assert place("NJ", "", "Jersey Street") == place("NJ", "", "New Jersey", "07102") == "NJ"
    assert place("CA", "", "San Jose") == "CA"                       # county matters only in New York


def test_effect_is_post_minus_pre_gap_against_comparison():
    law_q, cells = 2023 * 4, {}
    for k in range(-8, 8):
        q = law_q + k
        cells[("CA", q, "E", SOC)] = cell(10, 5 if k >= 0 else 0, wage=110_000 if k >= 0 else 100_000)
        cells[("TX", q, "E", SOC)] = cell(10, 0)
        cells[("TX", q, "F", SOC)] = cell(10, 10)       # an employer only in the comparison state does not enter
    pairs = differences(cells, "CA", {"TX"})
    assert {e for e, _ in pairs} == {"E"}
    assert effect(series(contributions(pairs, law_q, "range"))) == pytest.approx(0.5)
    assert effect(series(contributions(pairs, law_q, "log_wage"))) == pytest.approx(math.log(1.1))
    assert effect(series(contributions(pairs, law_q, "log_markup"))) == pytest.approx(0.0)
    assert fixed_composition(pairs, law_q, "range") == pytest.approx(0.5)


def test_effect_needs_enough_quarters_and_can_drop_one():
    assert effect({-2: 0.0, -1: 0.0, 0: 1.0, 1: 1.0, 2: 1.0, 3: 1.0}) is None
    by_q = {k: float(k >= 0) for k in range(-5, 5)} | {0: 10.0}
    assert effect(by_q, drop=0) == pytest.approx(1.0)


def test_fixed_composition_ignores_a_change_in_who_files():
    # Before the law only employer A files (gap 0); after it only B files (gap 1). The main estimate moves; the fixed mix has no pair.
    law_q, cells = 2023 * 4, {}
    for k in range(-4, 4):
        e = "A" if k < 0 else "B"
        cells[("CA", law_q + k, e, SOC)] = cell(10, 10 if e == "B" else 0)
        cells[("TX", law_q + k, e, SOC)] = cell(10, 0)
    pairs = differences(cells, "CA", {"TX"})
    assert effect(series(contributions(pairs, law_q, "range"))) == pytest.approx(1.0)
    assert fixed_composition(pairs, law_q, "range") is None


def test_cells_without_an_occupation_code_are_not_compared():
    cells = {("CA", 8, "E", ""): cell(10, 10), ("TX", 8, "E", ""): cell(10, 0)}
    assert differences(cells, "CA", {"TX"}) == {}


def test_most_influential_is_the_employer_that_moves_the_effect():
    law_q, cells = 2023 * 4, {}
    for k in range(-8, 8):
        q = law_q + k
        cells[("CA", q, "BIG", SOC)] = cell(100, 100 if k >= 0 else 0)
        cells[("TX", q, "BIG", SOC)] = cell(100, 0)
        cells[("CA", q, "SMALL", SOC)] = cell(10, 0)
        cells[("TX", q, "SMALL", SOC)] = cell(10, 0)
    top, share, without = most_influential(contributions(differences(cells, "CA", {"TX"}), law_q, "range"))
    assert top == "BIG" and share == pytest.approx(100 / 110) and without == pytest.approx(0.0)
    # A heavy employer with no change dilutes the effect, so removing it moves the effect most.
    for k in range(-8, 8):
        cells[("CA", law_q + k, "HEAVY", SOC)] = cell(1000, 0)
        cells[("TX", law_q + k, "HEAVY", SOC)] = cell(1000, 0)
    top, _, without = most_influential(contributions(differences(cells, "CA", {"TX"}), law_q, "range"))
    assert top == "HEAVY" and without == pytest.approx(100 / 110)


def test_zip_codes_stored_as_numbers_keep_their_leading_zero():
    from pipeline.panel import zip5
    assert zip5(7306.0) == zip5("07306-1234") == zip5(" 7306 ") == "07306" and zip5(None) == ""


def test_change_is_exact_at_the_threshold():
    # 10 of 30 before, 7 of 30 after: exactly ten points, which is not "under ten".
    d = {q: [30 if q == 0 else 0, 10 if q == 0 else 0] for q in range(4)} | {q: [30 if q == 4 else 0, 7 if q == 4 else 0] for q in range(4, 8)}
    from fractions import Fraction
    assert change(d, 4) == Fraction(-1, 10) and not abs(change(d, 4)) < Fraction(1, 10)


def test_switch_rule():
    up = {q: [5, 0] for q in range(4)} | {q: [5, 5] for q in range(4, 8)}
    assert switch(up, 4) == 1 and change(up, 4) == 1
    assert switch(up, 3) == 0                                   # the first quarter must already be mostly ranges
    phased = {q: [10, 0] for q in range(4)} | {4: [10, 7]} | {q: [10, 10] for q in range(5, 8)}
    assert switch(phased, 4) == 1                               # 70% in the first quarter, all ranges after
    down = {q: [5, 5] for q in range(4)} | {q: [5, 0] for q in range(4, 8)}
    assert switch(down, 4) == -1
    assert switch({q: [2, 0] for q in range(8)}, 4) is None and change({q: [2, 0] for q in range(8)}, 4) is None


def test_matched_switches_compare_the_same_employer_elsewhere():
    cells = {}
    for q in range(8):
        on = [5, 5 if q >= 4 else 0, 0.0, 0, 0.0]
        cells[("CA", q, "E", SOC)] = list(on)
        cells[("TX", q, "E", SOC)] = list(on)                # E switched in this comparison state too
        cells[("OR", q, "E", SOC)] = [5, 0, 0.0, 0, 0.0]     # and not in this one
    at, _ = by_employer(cells)
    assert matched_switches(at, [("E", "CA", 4)], {"TX", "OR"}) == {"observations": 1, "rate_here": 100.0, "rate_comparison": 50.0}


@pytest.mark.skipif(not (ROOT / "data/work/law_cells.parquet").exists() or not (ROOT / "site/data/laws.json").exists(),
                    reason="law study not built")
def test_published_effects_recompute_from_the_committed_cells():
    import pyarrow.parquet as pq
    from pipeline.law_study import LAWS, is_comparison, load_cells
    cells, _, _ = load_cells(pq.read_table(ROOT / "data/work/law_cells.parquet"))
    published = {p["place"]: p for p in json.loads((ROOT / "site/data/laws.json").read_text())["places"]}
    comparison = {p for p, *_ in cells if is_comparison(p)}
    for unit in ("CA", "IL"):
        contrib = contributions(differences(cells, unit, comparison), law_quarter(LAWS[unit].effective), "range")
        assert round(effect(series(contrib)) * 100, 4) == published[unit]["outcomes"]["range"]["effect"]


@pytest.mark.skipif(not (ROOT / "data/work/law_cells.parquet").exists() or not (ROOT / "site/data/laws.json").exists(),
                    reason="law study not built")
def test_steady_pair_counts_recount_without_the_pipeline():
    # The "1,016 of 1,260" sentence, recounted from the committed cells with none of the pipeline's functions and exact fractions.
    import collections
    from fractions import Fraction
    import pyarrow.parquet as pq
    laws = json.loads((ROOT / "site/data/laws.json").read_text())
    rows = pq.read_table(ROOT / "data/work/law_cells.parquet", columns=["place", "quarter", "employer", "n", "n_range"]).to_pylist()
    by_pair = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
    for r in rows:
        c = by_pair[(r["place"], r["employer"])][r["quarter"]]
        c[0] += r["n"]
        c[1] += r["n_range"]
    for p in laws["places"]:
        year, q = p["law_quarter"].split(" Q")
        q0 = int(year) * 4 + int(q) - 1
        steady = under_10 = 0
        for (unit, _), d in by_pair.items():
            if unit != p["place"]:
                continue
            before = [sum(d[k][i] for k in range(q0 - 4, q0) if k in d) for i in (0, 1)]
            after = [sum(d[k][i] for k in range(q0, q0 + 4) if k in d) for i in (0, 1)]
            if before[0] >= 15 and after[0] >= 15 and q0 in d:
                steady += 1
                under_10 += abs(Fraction(after[1], after[0]) - Fraction(before[1], before[0])) < Fraction(1, 10)
        assert (steady, under_10) == (p["switches"]["eligible"], p["switches"]["changed_under_10_points"]), p["place"]


@pytest.mark.skipif(not (ROOT / "site/data/laws.json").exists(), reason="law study not built")
def test_made_up_law_comparisons_recompute_from_the_published_made_up_laws():
    # The pooled range and each law's same-quarter comparison, from the published list of made-up laws.
    import statistics
    laws = json.loads((ROOT / "site/data/laws.json").read_text())
    for i, outcome in enumerate(("range", "log_wage", "log_markup")):
        values = [m[2 + i] for m in laws["made_up_laws"] if m[2 + i] is not None]
        spread, cuts = laws["placebo"][outcome], statistics.quantiles(values, n=40, method="inclusive")
        assert len(values) == spread["n"]
        assert abs(cuts[0] - spread["p2_5"]) < 0.01 and abs(cuts[-1] - spread["p97_5"]) < 0.01
    beyond = []
    for p in laws["places"]:
        e, sq = p["outcomes"]["range"]["effect"], p["outcomes"]["range"]["same_quarter"]
        same = [m[2] for m in laws["made_up_laws"] if m[1] == p["law_quarter"] and m[2] is not None]
        assert len(same) == sq["n"] and round(min(same), 4) == sq["low"] and round(max(same), 4) == sq["high"]
        # Published effects are rounded to two places, so a made-up effect within 0.005 of the law's could fall either way.
        if all(abs(x - e) > 0.005 for x in same):
            assert sum((x >= e) if e >= 0 else (x <= e) for x in same) == sq["same_side"]
        if sq["same_side"] == 0:
            beyond.append(p["place"])
    assert beyond == ["CA", "VT"]       # the two laws the site names as beyond every made-up law on their quarter


@pytest.mark.skipif(not (ROOT / "data/work/law_cells.parquet").exists() or not (ROOT / "site/data/laws.json").exists(),
                    reason="law study not built")
def test_california_based_switches_recount_without_the_pipeline():
    # "21 of the 43 ... 6,626 of the 7,505 filings" and the 2023 Q1 rate, recounted from the committed cells.
    import collections
    import pyarrow.parquet as pq
    laws = json.loads((ROOT / "site/data/laws.json").read_text())
    ca = next(p for p in laws["places"] if p["place"] == "CA")
    rows = pq.read_table(ROOT / "data/work/law_cells.parquet", columns=["place", "quarter", "employer", "n", "n_range"]).to_pylist()
    pooled, in_ca = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0])), collections.defaultdict(collections.Counter)
    for r in rows:
        c = pooled[r["employer"]][r["quarter"]]
        c[0] += r["n"]
        c[1] += r["n_range"]
        if r["place"] == "CA":
            in_ca[r["employer"]][r["quarter"]] += r["n"]
    quarters = sorted({q for d in pooled.values() for q in d})
    usable = [q for q in quarters if q - 4 >= quarters[0] and q + 3 <= quarters[-1]]
    span = lambda d, a, b, i: sum(d[q][i] for q in range(a, b) if q in d)

    def sharp(d, q0):       # 1 to ranges, -1 away, 0 neither, None with too few filings
        n0, r0, n1, r1 = span(d, q0 - 4, q0, 0), span(d, q0 - 4, q0, 1), span(d, q0, q0 + 4, 0), span(d, q0, q0 + 4, 1)
        if n0 < 15 or n1 < 15 or q0 not in d or not d[q0][0]:
            return None
        first = d[q0][1] / d[q0][0]
        return 1 if r0 / n0 < 0.1 and r1 / n1 > 0.8 and first > 0.5 else -1 if r0 / n0 > 0.8 and r1 / n1 < 0.1 and first < 0.5 else 0
    based = lambda e, q0: 2 * sum(in_ca[e][q] for q in range(q0 - 4, q0)) >= span(pooled[e], q0 - 4, q0, 0)
    q0 = 2023 * 4
    first, at_risk, outside = [], [0, 0], [0, 0, 0, 0]      # outside California: filings and ranges the year before, then the year from the switch
    each = []               # one employer at a time: [filings, ranges] in states without a law in the year from its switch
    no_law = set(laws["comparison_states"])
    for e, d in pooled.items():
        s = next((sharp(d, q) for q in usable if sharp(d, q)), None), next((q for q in usable if sharp(d, q)), None)
        if s[0] == 1 and s[1] in (q0, q0 + 1):
            first.append((span(d, s[1], s[1] + 4, 0), based(e, s[1])))
            if based(e, s[1]):
                ca_rows = [r for r in rows if r["employer"] == e and r["place"] == "CA"]
                for k, (a, b) in enumerate(((s[1] - 4, s[1]), (s[1], s[1] + 4))):
                    outside[2 * k] += span(d, a, b, 0) - sum(r["n"] for r in ca_rows if a <= r["quarter"] < b)
                    outside[2 * k + 1] += span(d, a, b, 1) - sum(r["n_range"] for r in ca_rows if a <= r["quarter"] < b)
        q = next((q for q in (q0, q0 + 1) if sharp(d, q) == 1 and based(e, q)), None)
        if q is not None:
            each.append([sum(r[k] for r in rows if r["employer"] == e and r["place"] in no_law and q <= r["quarter"] < q + 4) for k in ("n", "n_range")])
        now = sharp(d, q0)
        if now is not None and span(d, q0 - 4, q0, 1) / span(d, q0 - 4, q0, 0) < 0.1 and based(e, q0):
            at_risk[0] += now == 1
            at_risk[1] += 1
    fs = ca["based_here"]["first_switches"]
    assert (len(first), sum(n for n, _ in first), sum(b for _, b in first), sum(n for n, b in first if b)) == \
        (fs["employers"], fs["filings"], fs["based_here"], fs["filings_based_here"]) == (43, 7505, 21, 6626)
    assert next(r[1:3] for r in ca["based_here"]["by_quarter"] if r[0] == "2023 Q1") == at_risk == [15, 223]
    assert fs["outside_before"] + fs["outside_after"] == outside == [2197, 53, 1646, 1474]
    # "five of the six with enough filings in states without such a law": the same switchers one at a time.
    told = [(n, r) for n, r in each if n >= 15]
    out = ca["based_here"]["no_law_states"]
    assert (len(each), len(told), sum(r / n > 0.8 for n, r in told)) == \
        (ca["based_here"]["switched_in_either_quarter"], out["enough_filings"], out["mostly_ranges"]) == (24, 6, 5)
    assert out["largest"] == ["Apple Inc.", "Adobe Inc.", "ServiceNow, Inc."]
    # "32.6% ... 39.3%": every California filing in the year before the law and the year from it, with no matching.
    year = lambda a, b: [sum(r[k] for r in rows if r["place"] == "CA" and a <= r["quarter"] < b) for k in ("n", "n_range")]
    assert (ca["raw"]["before"], ca["raw"]["after"]) == (year(q0 - 4, q0), year(q0, q0 + 4)) == ([109128, 35528], [92139, 36251])


@pytest.mark.skipif(not (ROOT / "data/work/law_cells.parquet").exists(), reason="law cells not built")
def test_published_cells_carry_no_number_in_place_of_a_name():
    # Some employers type a tax ID, DUNS or phone number into the name field; none may reach the published cells.
    import re
    import pyarrow.parquet as pq
    table = pq.read_table(ROOT / "data/work/law_cells.parquet", columns=["employer", "employer_name"])
    long_number = re.compile(r"(\d[ .\-]*){9}")
    for column in ("employer", "employer_name"):
        assert not [v for v in set(table.column(column).to_pylist()) if long_number.search(v)], column
