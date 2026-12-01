"""Check the built site data against the raw Department of Labor files.

Skipped when data/raw or site/data is missing. Takes about 30 seconds.
"""
import json
import random
import statistics
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline.build import FILES  # noqa: E402

RAW, OUT, WORK = ROOT / "data/raw", ROOT / "site/data", ROOT / "data/work"
pytestmark = pytest.mark.skipif(not (OUT / "meta.json").exists(), reason="built data not present; run the build first")
needs_raw = pytest.mark.skipif(not all((RAW / f).exists() for f in FILES), reason="raw spreadsheets not downloaded")


@pytest.fixture(scope="module")
def raw():
    """case number -> (wage amount, unit, employer, title, status, full-time flag), straight from the xlsx."""
    import python_calamine
    out = {}
    for name in FILES:
        rows = python_calamine.CalamineWorkbook.from_path(str(RAW / name)).get_sheet_by_index(0).to_python()
        c = {n: i for i, n in enumerate(rows[0])}
        for r in rows[1:]:
            out.setdefault(r[c["CASE_NUMBER"]], (r[c["WAGE_RATE_OF_PAY_FROM"]], r[c["WAGE_UNIT_OF_PAY"]], r[c["EMPLOYER_NAME"]],
                                                 r[c["JOB_TITLE"]], r[c["CASE_STATUS"]], r[c["FULL_TIME_POSITION"]]))
    return out


PER_YEAR = {"Year": 1, "Month": 12, "Bi-Weekly": 26, "Week": 52, "Hour": 2080}


def test_filter_counts_add_up():
    fc = json.loads((OUT / "meta.json").read_text())["filter_counts"]
    assert fc["rows_read"] - sum(v for k, v in fc.items() if k.startswith("dropped_")) == fc["kept"]


def test_stored_titles_match_the_current_parser():
    """The committed kept-filings table carries parsed titles; they must be what the rules give today."""
    import pyarrow.parquet as pq
    from pipeline.build import title_fields
    cols = ["title_raw", "title", "family", "level", "rank_prefix", "rank_grade"]
    for row in pq.read_table(WORK / "filings.parquet", columns=cols).to_pylist():
        raw_title = row.pop("title_raw")
        assert title_fields(raw_title) == row, raw_title


def test_every_ladder_is_in_the_opening_figure():
    """ladders.json holds exactly the ladders in the employer files, each once, with the same medians and levels."""
    expected = []
    for path in (OUT / "ladder").glob("*.json"):
        d = json.loads(path.read_text())
        for index, ladder in enumerate(d["ladders"]):
            expected.append([d["employer"], path.stem, index, ladder["family"], int(any(r.get("flag") for r in ladder["rungs"])),
                             [r["median"] for r in ladder["rungs"]], [r["level"] for r in ladder["rungs"]]])
    listed = json.loads((OUT / "ladders.json").read_text())
    assert sorted(listed) == sorted(expected)
    assert len(listed) == json.loads((OUT / "meta.json").read_text())["totals"]["ladders"]


def test_title_pages_can_be_ranked():
    """Every title page has at least two employers with enough filings to be listed."""
    floor = json.loads((OUT / "meta.json").read_text())["thresholds"]["min_ranked_filings"]
    for path in (OUT / "title").glob("*.json"):
        per_employer = {}
        for emp_i, *_ in json.loads(path.read_text())["filings"]:
            per_employer[emp_i] = per_employer.get(emp_i, 0) + 1
        assert sum(n >= floor for n in per_employer.values()) >= 2, path.name


@needs_raw
def test_ladder_filings_match_raw(raw):
    rng = random.Random(7)
    files = sorted((OUT / "ladder").glob("*.json"))
    for path in rng.sample(files, 40):
        for ladder in json.loads(path.read_text())["ladders"]:
            for rung in ladder["rungs"]:
                wages = []
                for wage, case, _ in rung["filings"]:
                    amount, unit, _, _, status, full_time = raw[case]
                    assert int(amount * PER_YEAR[unit] + 0.5) == wage, case
                    assert status in ("Certified", "Certified - Withdrawn") and full_time == "Y", case
                    wages.append(wage)
                assert len(wages) == rung["n"] >= 10
                assert int(statistics.median(wages) + 0.5) == rung["median"]


def test_steps_recompute():
    for path in (OUT / "ladder").glob("*.json"):
        for ladder in json.loads(path.read_text())["ladders"]:
            for lo, hi in zip(ladder["rungs"], ladder["rungs"][1:]):
                assert hi["step_pct"] == round((hi["median"] / lo["median"] - 1) * 100, 1)


@needs_raw
def test_position_filings_match_raw(raw):
    rng = random.Random(11)
    files = sorted((OUT / "title").glob("*.json"))
    for path in rng.sample(files, 25):
        d = json.loads(path.read_text())
        for emp_i, _, wage, case, _ in rng.sample(d["filings"], min(200, len(d["filings"]))):
            amount, unit, *_ = raw[case]
            assert int(amount * PER_YEAR[unit] + 0.5) == wage, case


def test_readme_numbers_match_the_build():
    meta, readme = json.loads((OUT / "meta.json").read_text()), (ROOT / "README.md").read_text()
    t, st = meta["totals"], meta["steps"]
    assert readme.count(f"{t['filings']:,}") == 2
    assert f"across {t['steps']} steps between neighboring levels at {t['ladder_employers']} employers" in readme
    assert f"the median step is {st['median']:.1f}% (middle half {st['p25']:.1f}% to {st['p75']:.1f}%)" in readme
    assert f"the median step is {meta['grid']['floor_step_median']:.1f}%." in readme
    laws = json.loads((OUT / "laws.json").read_text())
    assert f"Across {laws['filings']:,} filings received from" in readme


def test_build_leaves_the_law_study_output_alone(tmp_path):
    from pipeline.build import clear_outputs
    (tmp_path / "title").mkdir()
    (tmp_path / "title/old.json").write_text("{}")
    (tmp_path / "laws.json").write_text("{}")
    clear_outputs(tmp_path)
    assert (tmp_path / "laws.json").exists() and not list((tmp_path / "title").iterdir()) and (tmp_path / "ladder").is_dir()


def test_published_filings_carry_no_tax_ids():
    import re
    import pyarrow.parquet as pq
    keys = set(pq.read_table(WORK / "filings.parquet", columns=["employer_key"]).column(0).to_pylist())
    assert keys and all(re.fullmatch(r"E\d{5}", k) for k in keys)
    # Nor a tax ID, DUNS or phone number typed into the name field: no run of nine or more digits in any published name.
    names = set(pq.read_table(WORK / "filings.parquet", columns=["employer_raw"]).column(0).to_pylist())
    assert not [n for n in names if any(sum(c.isdigit() for c in m) >= 9 for m in re.findall(r"\d[\d .\-]*\d", n))]
