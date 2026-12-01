"""Rebuild every number on the site from the raw Department of Labor files.

    .venv/bin/python -m pipeline.build

Reads   data/raw/LCA_Disclosure_Data_FY2026_Q{1..4}.xlsx  (unchanged downloads)
        or, when those are absent, the committed data/work/filings.parquet and sources.json
Writes  data/work/filings.parquet   one row per kept filing (only when read from the raw files)
        data/work/sources.json      file hashes and the count each filter removed
        site/data/meta.json         sources, hashes, filter counts, headline numbers
        site/data/titles.json       index of job titles
        site/data/title/<slug>.json every kept filing for that title
        site/data/employers.json    index of employers with a ladder
        site/data/ladder/<slug>.json rungs, steps and the filings behind them
        site/data/families.json     the same job family across employers
        site/data/ladders.json      every ladder in one list, for the opening figure
        site/data/grid.json         each step beside the step in the prevailing wage
        docs/METHOD.md              definitions, checks and limits, with the build's numbers
"""
from __future__ import annotations

import collections
import hashlib
import json
import math
import random
import re
import shutil
import statistics
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import python_calamine

from . import method_doc
from .rules import annualize, employer_key, fein_key, parse_title, step_pct

ROOT = Path(__file__).resolve().parents[1]
RAW, WORK, OUT = ROOT / "data/raw", ROOT / "data/work", ROOT / "site/data"
SOURCE_PAGE = "https://www.dol.gov/agencies/eta/foreign-labor/performance"
FILES = [f"LCA_Disclosure_Data_FY2026_Q{q}.xlsx" for q in (1, 2, 3, 4)]
KEEP_STATUS = {"Certified", "Certified - Withdrawn"}

MIN_TITLE_FILINGS = 30   # a title needs this many filings to get a page
MIN_RANKED_FILINGS = 5   # the smallest group the site lists: an employer needs this many filings to be ranked for a title
MIN_RUNG_FILINGS = 10    # a rung needs this many filings at one employer
MIN_RUNGS = 2            # a ladder needs at least this many rungs
MIN_FAMILY_EMPLOYERS = 5  # a job family is compared across employers when this many have a ladder for it


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def tidy_name(name: str) -> str:
    """Employers that file in ALL CAPS are shown in title case; other spellings are shown as filed."""
    if name != name.upper():
        return name
    keep = {"LLC", "LLP", "LP", "USA", "US", "NA", "PC", "II", "III", "IT", "AI", "IBM", "UST", "BDO", "BBDO"}
    # Each run of letters is capitalized on its own ("WAL-MART" -> "Wal-Mart", "AT&T" -> "At&T");
    # short all-consonant words are initialisms and stay in capitals ("KPMG", "HCL").
    def word(m):
        w = m.group()
        return w if w in keep or (len(w) <= 5 and not set(w) & set("AEIOUY")) else w.capitalize()
    return re.sub(r"[A-Z]+", word, name).replace("At&T", "AT&T")


def without_numbers(text: str) -> str:
    """The text without any run of nine or more digits (spaces, dots and hyphens allowed inside the run), and without
    a bracket that holds one: some employers type a tax ID, DUNS or phone number into the name field, and names are
    published. Text with no letter at all, such as a date or a code filed in place of a name, comes back empty."""
    long = lambda m: "" if sum(c.isdigit() for c in m.group()) >= 9 else m.group()
    out = re.sub(r"[\[(][^\[\]()]*[\])]|\d[\d .\-]*\d", long, text)
    out = text if out == text else re.sub(r"\s+", " ", out).strip(" -[(:,")       # a name with no such number is left untouched
    return out if any(c.isalpha() for c in out) else ""


def half_up(x: float) -> int:
    """Round half up, the same as Math.round in the browser."""
    return int(x + 0.5)


def quartiles(v: list[float]) -> tuple[int, int, int]:
    v = sorted(v)
    if len(v) == 1:
        return int(v[0]), int(v[0]), int(v[0])
    q = statistics.quantiles(v, n=4, method="inclusive")
    return half_up(q[0]), half_up(statistics.median(v)), half_up(q[2])


def load() -> tuple[list[dict], list[dict], dict]:
    """Kept filings, source file records, and the count each filter removed.

    A clone without the 344 MB raw downloads rebuilds from the committed kept-filings table.
    """
    if all((RAW / name).exists() for name in FILES):
        filings, sources, counts = load_raw()
        WORK.mkdir(parents=True, exist_ok=True)
        pq.write_table(pa.Table.from_pylist(filings), WORK / "filings.parquet", compression="zstd")
        json.dump({"sources": sources, "filter_counts": counts}, (WORK / "sources.json").open("w"), indent=1)
        return filings, sources, counts
    print("Raw files not found in data/raw; rebuilding from data/work/filings.parquet.")
    saved = json.load((WORK / "sources.json").open())
    filings = pq.read_table(WORK / "filings.parquet").to_pylist()
    for f in filings:   # titles are parsed again from the stored raw title, so the current rules always apply
        fields = title_fields(f["title_raw"])
        if fields is None:
            raise ValueError(f"{f['case']}: title no longer parses; rebuild from the raw files to refresh the filter counts")
        f.update(fields)
    return filings, saved["sources"], saved["filter_counts"]


def title_fields(raw_title: str) -> dict | None:
    """The parsed-title columns of a filing, or None when the title is unusable."""
    title = parse_title(raw_title)
    if title is None:
        return None
    return {"title": title.label, "family": title.family, "level": title.level_label,
            "rank_prefix": title.rank[0], "rank_grade": title.rank[1]}


def load_raw() -> tuple[list[dict], list[dict], dict]:
    """Read the raw files, apply the filters in order, and count what each filter removes."""
    filings, sources, seen = [], [], set()
    counts = collections.Counter()
    for name in FILES:
        path = RAW / name
        rows = python_calamine.CalamineWorkbook.from_path(str(path)).get_sheet_by_index(0).to_python()
        col = {n: k for k, n in enumerate(rows[0])}
        sources.append({"file": name, "url": f"https://www.dol.gov/media/{name}", "page": SOURCE_PAGE,
                        "sha256": sha256(path), "bytes": path.stat().st_size, "rows": len(rows) - 1})
        for r in rows[1:]:
            g = lambda k: r[col[k]]
            counts["rows_read"] += 1
            if g("CASE_NUMBER") in seen:
                counts["dropped_duplicate_case"] += 1
                continue
            seen.add(g("CASE_NUMBER"))
            if g("CASE_STATUS") not in KEEP_STATUS:
                counts["dropped_not_certified"] += 1
                continue
            if g("FULL_TIME_POSITION") != "Y":
                counts["dropped_part_time"] += 1
                continue
            wage = annualize(g("WAGE_RATE_OF_PAY_FROM") or None, g("WAGE_UNIT_OF_PAY"))
            if wage is None:
                counts["dropped_wage_implausible"] += 1
                continue
            title = title_fields(str(g("JOB_TITLE")))
            employer = without_numbers(str(g("EMPLOYER_NAME")).strip())
            if title is None or not employer:
                counts["dropped_no_title_or_employer"] += 1
                continue
            counts["kept"] += 1
            d = g("DECISION_DATE")
            fein = fein_key(g("EMPLOYER_FEIN"))
            wage_to = annualize(g("WAGE_RATE_OF_PAY_TO") or None, g("WAGE_UNIT_OF_PAY"))
            top, bottom = g("WAGE_RATE_OF_PAY_TO"), g("WAGE_RATE_OF_PAY_FROM")
            prevailing = annualize(g("PREVAILING_WAGE") or None, g("PW_UNIT_OF_PAY"))
            filings.append({
                "case": g("CASE_NUMBER"), "file": name, "decided": d.isoformat() if hasattr(d, "isoformat") else str(d),
                "employer_raw": employer, "employer_key": fein or employer_key(employer),
                "title_raw": str(g("JOB_TITLE")).strip(), **title,
                "city": str(g("WORKSITE_CITY")).strip().title(), "state": str(g("WORKSITE_STATE")).strip(),
                "wage": half_up(wage), "wage_unit": g("WAGE_UNIT_OF_PAY"), "pw_level": g("PW_WAGE_LEVEL") or None,
                # A range was filed when the form gives a top above the bottom. The top is kept as a wage
                # only when it is plausible, for the midpoint check; the range mark uses range_filed.
                "range_filed": bool(top) and float(top) > float(bottom),
                "wage_to": half_up(wage_to) if wage_to and wage_to > wage else None,
                "status": g("CASE_STATUS"), "positions": int(g("TOTAL_WORKER_POSITIONS") or 1),
                "amended": int(g("AMENDED_PETITION") or 0) > 0, "new_employment": int(g("NEW_EMPLOYMENT") or 0) > 0,
                # The offered wage may not be below the reported prevailing wage (20 CFR 655.731; the
                # employer's own actual wage, which the file does not report, also binds). Filings equal
                # to it after annualizing and rounding to the dollar are tracked and can be dropped as a check.
                "prevailing": half_up(prevailing) if prevailing is not None else None,
                "at_prevailing": prevailing is not None and half_up(prevailing) == half_up(wage),
                "worksites": int(g("TOTAL_WORKSITE_LOCATIONS") or 1),
            })
    # The kept-filings table is published, so it carries a project-made employer ID in place of the federal
    # tax ID: E and a number, in the order employers first appear in the files. It groups the same filings.
    ids: dict[str, str] = {}
    for f in filings:
        f["employer_key"] = ids.setdefault(f["employer_key"], f"E{len(ids) + 1:05d}")
    return filings, sources, dict(counts)


def build_ladders(filings: list[dict], wage=lambda f: f["wage"], min_rung: int = MIN_RUNG_FILINGS) -> dict[str, list[dict]]:
    """employer key -> ladders. A rung is a level with enough filings; a step compares neighbouring rungs."""
    by_emp = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(list)))
    for f in filings:
        by_emp[f["employer_key"]][f["family"]][(f["rank_prefix"], f["rank_grade"], f["level"])].append(f)
    out = {}
    for key, fams in by_emp.items():
        ladders = []
        for family, levels in fams.items():
            rungs = []
            for (rp, rg, level), rows in sorted(levels.items()):
                if len(rows) < min_rung:
                    continue
                p25, med, p75 = quartiles([wage(r) for r in rows])
                rungs.append({"level": level, "title": rows[0]["title"], "n": len(rows), "p25": p25, "median": med,
                              "p75": p75, "graded": rg > 0, "rows": rows})
            # Where a numbered level qualifies as a rung, an unnumbered, unprefixed title is ambiguous
            # (it could sit anywhere on the scale), so it is left off the ladder. Numbered titles
            # below the filing threshold do not trigger this: a handful of "Engineer 2" filings
            # should not remove an employer's main "Engineer" rung.
            if any(r["graded"] for r in rungs):
                rungs = [r for r in rungs if r["graded"] or r["level"] != "Base"]
            for r in rungs:
                del r["graded"]
            if len(rungs) < MIN_RUNGS:
                continue
            for lo, hi in zip(rungs, rungs[1:]):
                hi["step_pct"] = step_pct(lo["median"], hi["median"])
                # Outside this band the step is more often a filing artifact than a pay step.
                if not -10 <= hi["step_pct"] <= 60:
                    hi["flag"] = True
            ladders.append({"family": _family_label(rungs[0]["rows"][0]), "n": sum(r["n"] for r in rungs), "rungs": rungs})
        if ladders:
            ladders.sort(key=lambda l: -l["n"])
            out[key] = ladders
    return out


def _family_label(f: dict) -> str:
    from .rules import _pretty
    return _pretty(f["family"])


def step_ids(ladders_by_employer: dict[str, list[dict]]) -> dict[tuple, float]:
    """(employer key, family, lower level, upper level) -> step, so two builds can be compared step by step."""
    return {(key, l["family"], lo["level"], hi["level"]): hi["step_pct"]
            for key, ladders in ladders_by_employer.items() for l in ladders for lo, hi in zip(l["rungs"], l["rungs"][1:])}


def numbered_neighbour_steps(ladders_by_employer: dict[str, list[dict]]) -> list[float]:
    """Steps between consecutive numbered levels under the same seniority word (Engineer 2 to Engineer 3).

    These pairs do not depend on the fixed ordering of seniority words, so they check that ordering.
    """
    rank = lambda rung: (rung["rows"][0]["rank_prefix"], rung["rows"][0]["rank_grade"])
    return [hi["step_pct"] for ladders in ladders_by_employer.values() for l in ladders for lo, hi in zip(l["rungs"], l["rungs"][1:])
            if rank(lo)[0] == rank(hi)[0] and rank(lo)[1] > 0 and rank(hi)[1] == rank(lo)[1] + 1]


def steps_of(ladders_by_employer: dict[str, list[dict]]) -> list[tuple[str, float]]:
    """(employer key, step) for every pair of neighbouring rungs."""
    return [(key, r["step_pct"]) for key, ladders in ladders_by_employer.items() for l in ladders for r in l["rungs"] if "step_pct" in r]


def median_interval(steps: list[tuple[str, float]], reps: int = 2000, seed: int = 20261126) -> list[float]:
    """95% interval for the median step, resampling employers with replacement.

    Steps at one employer are not independent draws, so whole employers are resampled.
    The seed is fixed so that the build is reproducible.
    """
    by_employer = collections.defaultdict(list)
    for key, step in steps:
        by_employer[key].append(step)
    groups, rng, medians = list(by_employer.values()), random.Random(seed), []
    for _ in range(reps):
        medians.append(statistics.median([s for g in rng.choices(groups, k=len(groups)) for s in g]))
    medians.sort()
    return [round(medians[int(reps * 0.025)], 1), round(medians[int(reps * 0.975) - 1], 1)]


def grid_comparison(ladders_by_employer: dict[str, list[dict]]) -> list[dict]:
    """Each step beside the same step rebuilt from the reported prevailing wage.

    If the offered-wage step between two rungs matches the step in the reported prevailing wage
    between them, the ladder is spaced like the prevailing wages filed with it. A rung needs five
    filings with a prevailing wage to be compared.
    """
    out = []
    for key, ladders in ladders_by_employer.items():
        for ladder in ladders:
            for lo, hi in zip(ladder["rungs"], ladder["rungs"][1:]):
                a = [f["prevailing"] for f in lo["rows"] if f["prevailing"]]
                b = [f["prevailing"] for f in hi["rows"] if f["prevailing"]]
                if len(a) < 5 or len(b) < 5:
                    continue
                both = lo["rows"] + hi["rows"]
                out.append({"employer": key, "wage_step": hi["step_pct"],
                            "floor_step": step_pct(statistics.median(a), statistics.median(b)),
                            "at_floor": round(sum(f["at_prevailing"] for f in both) / len(both), 3)})
    return out


def within_city_steps(ladders_by_employer: dict[str, list[dict]], keep=lambda f: True) -> list[tuple[str, float]]:
    """Steps re-measured among filings whose first-listed worksite is the same city.

    For each step the city is the one that maximizes the smaller of the two rungs' filing counts
    (five or more on each rung; ties go to the first city alphabetically). `keep` restricts the filings.
    """
    out = []
    for key, ladders in ladders_by_employer.items():
        for ladder in ladders:
            for lo, hi in zip(ladder["rungs"], ladder["rungs"][1:]):
                place = lambda f: (f["city"], f["state"])
                rows_lo, rows_hi = [f for f in lo["rows"] if keep(f)], [f for f in hi["rows"] if keep(f)]
                n_lo, n_hi = collections.Counter(map(place, rows_lo)), collections.Counter(map(place, rows_hi))
                shared = {c: min(n_lo[c], n_hi[c]) for c in n_lo if min(n_lo[c], n_hi[c]) >= 5}
                if not shared:
                    continue
                city = max(sorted(shared), key=shared.get)
                med = lambda rows: statistics.median([f["wage"] for f in rows if place(f) == city])
                out.append((key, step_pct(med(rows_lo), med(rows_hi))))
    return out


def spread_summary(ladders_by_employer: dict[str, list[dict]]) -> dict:
    """How wide pay is inside a rung, beside how far apart rungs are.

    rung_spread: median over rungs of (75th percentile / 25th percentile - 1), in percent.
    between_share: for each ladder, the share of the variance of log wages that lies between
    its rungs rather than inside them; the median and quartiles over ladders.
    """
    spreads, shares = [], []
    for ladders in ladders_by_employer.values():
        for ladder in ladders:
            logs = [[math.log(f["wage"]) for f in r["rows"]] for r in ladder["rungs"]]
            for r in ladder["rungs"]:
                spreads.append((r["p75"] / r["p25"] - 1) * 100)
            everything = [x for rung in logs for x in rung]
            grand, total = statistics.fmean(everything), statistics.pvariance(everything)
            if total > 0:
                between = sum(len(rung) * (statistics.fmean(rung) - grand) ** 2 for rung in logs) / len(everything)
                shares.append(between / total * 100)
    q = statistics.quantiles(shares, n=4, method="inclusive")
    return {"rungs": len(spreads), "rung_spread_median": round(statistics.median(spreads), 1),
            "ladders": len(shares), "between_share": [round(x, 1) for x in q]}


PW_LEVELS = {"I": 1, "II": 2, "III": 3, "IV": 4}


def level_order_check(ladders_by_employer: dict[str, list[dict]], keep=lambda f: True) -> dict:
    """External check on level order, using a field the ladders are not built from.

    Each filing carries a Department of Labor wage level (I to IV). If the title-based order is
    right, the upper rung of a step should carry the higher average wage level. `keep` restricts
    the filings compared; a rung needs five of them with a wage level to be tested.
    """
    agree = disagree = tie = untested = 0
    for ladders in ladders_by_employer.values():
        for ladder in ladders:
            pw = []
            for r in ladder["rungs"]:
                lv = [PW_LEVELS[x["pw_level"]] for x in r["rows"] if x["pw_level"] in PW_LEVELS and keep(x)]
                pw.append(sum(lv) / len(lv) if len(lv) >= 5 else None)
            for lo, hi in zip(pw, pw[1:]):
                if lo is None or hi is None:
                    untested += 1
                elif hi > lo + 0.05:
                    agree += 1
                elif hi < lo - 0.05:
                    disagree += 1
                else:
                    tie += 1
    tested = agree + tie + disagree
    return {"agree": agree, "tie": tie, "disagree": disagree, "untested": untested,
            "agree_share": round(agree / tested * 100, 1) if tested else None}


def clear_outputs(out: Path) -> None:
    """Empty the two folders this build fills. Other files in `out` are overwritten one by one, and
    laws.json, which only pipeline.law_study writes, is left alone."""
    for sub in ("title", "ladder"):
        shutil.rmtree(out / sub, ignore_errors=True)
        (out / sub).mkdir(parents=True)


def main() -> None:
    filings, sources, counts = load()
    clear_outputs(OUT)

    # Display name for each employer key = its most common spelling.
    names = collections.defaultdict(collections.Counter)
    for f in filings:
        names[f["employer_key"]][f["employer_raw"]] += 1
    display = {k: tidy_name(c.most_common(1)[0][0]) for k, c in names.items()}
    # Two employer IDs can share a name; the project-made ID tells them apart.
    shared_names = {n for n, k in collections.Counter(display.values()).items() if k > 1}
    for k, name in display.items():
        if name in shared_names:
            display[k] = f"{name} ({k})"

    used_slugs: set[str] = set()

    # ---- Position view: one file per title, every filing listed.
    by_title = collections.defaultdict(list)
    for f in filings:
        by_title[f["title"]].append(f)
    titles = []
    for label, rows in by_title.items():
        emps = sorted({r["employer_key"] for r in rows})
        per_employer = collections.Counter(r["employer_key"] for r in rows)
        if len(rows) < MIN_TITLE_FILINGS or sum(n >= MIN_RANKED_FILINGS for n in per_employer.values()) < 2:
            continue   # a ranking needs at least two employers that can be ranked
        locs = sorted({f'{r["city"]}, {r["state"]}' for r in rows})
        ei, li = {e: i for i, e in enumerate(emps)}, {l: i for i, l in enumerate(locs)}
        s = slug(label)
        # Each filing: employer index, worksite index, wage, case number, 1 if a wage range was filed.
        json.dump({"title": label, "employers": [display[e] for e in emps], "locations": locs,
                   "filings": [[ei[r["employer_key"]], li[f'{r["city"]}, {r["state"]}'], r["wage"], r["case"], int(r["range_filed"])] for r in rows]},
                  (OUT / "title" / f"{s}.json").open("w"), separators=(",", ":"))
        titles.append([label, len(rows), len(emps), s])
    titles.sort(key=lambda t: -t[1])
    json.dump(titles, (OUT / "titles.json").open("w"), separators=(",", ":"))

    # ---- Ladder view: employer x family -> rungs ordered by level.
    employers, all_steps = [], []
    families = collections.defaultdict(list)
    all_ladders = build_ladders(filings)
    order_check = level_order_check(all_ladders)
    grid, spread, city_steps = grid_comparison(all_ladders), spread_summary(all_ladders), within_city_steps(all_ladders)
    city_single = within_city_steps(all_ladders, lambda f: f["worksites"] == 1)
    numbered, base_ids = numbered_neighbour_steps(all_ladders), step_ids(all_ladders)
    keyed_steps = steps_of(all_ladders)
    order_check_above = level_order_check(all_ladders, lambda f: f["prevailing"] is not None and f["wage"] > f["prevailing"])
    for key, ladders in all_ladders.items():
        for ladder in ladders:
            on_ladder = [f for r in ladder["rungs"] for f in r["rows"]]
            ranged = sum(1 for f in on_ladder if f["range_filed"])
            ladder["range_share"] = round(ranged / len(on_ladder) * 100)
            ladder["range_majority"] = 2 * ranged >= len(on_ladder)   # decided on counts, not on the rounded share
            for r in ladder["rungs"]:
                if "step_pct" in r:
                    all_steps.append(r["step_pct"])
                rows = r.pop("rows")
                r["filings"] = [[x["wage"], x["case"], x["title_raw"]] for x in rows]
        s_ = slug(display[key]) or key
        s_ = s_ if s_ not in used_slugs else f"{s_}-{key.lower()}"
        used_slugs.add(s_)
        json.dump({"employer": display[key], "ladders": ladders},
                  (OUT / "ladder" / f"{s_}.json").open("w"), separators=(",", ":"))
        employers.append([display[key], sum(l["n"] for l in ladders), len(ladders), s_])
        for i, l in enumerate(ladders):
            families[l["family"]].append({"employer": display[key], "slug": s_, "index": i, "n": l["n"], "range_majority": l["range_majority"], "flag": any(r.get("flag") for r in l["rungs"]),
                                          "rungs": [[r["level"], r["median"], r["n"]] for r in l["rungs"]]})
    employers.sort(key=lambda e: -e[1])
    json.dump(employers, (OUT / "employers.json").open("w"), separators=(",", ":"))
    # Every ladder in one list, for the opening figure: [employer, slug, index, family, flagged, medians, levels].
    json.dump(sorted(([r["employer"], r["slug"], r["index"], f, int(r["flag"]), [m for _, m, _ in r["rungs"]], [lv for lv, _, _ in r["rungs"]]]
                      for f, rows in families.items() for r in rows), key=lambda r: (r[0], r[2])),
              (OUT / "ladders.json").open("w"), separators=(",", ":"))
    # The same job family across employers: both of the site's questions in one table.
    shared = {f: sorted(rows, key=lambda r: -r["rungs"][-1][1]) for f, rows in families.items() if len(rows) >= MIN_FAMILY_EMPLOYERS}
    json.dump(dict(sorted(shared.items(), key=lambda kv: -len(kv[1]))), (OUT / "families.json").open("w"), separators=(",", ":"))

    # ---- Robustness: the median step under other defensible counting choices.
    far_above = lambda f: bool(f["prevailing"]) and f["wage"] > 3 * f["prevailing"]   # often a yearly wage filed with a monthly unit

    def median_step(rows, wage=lambda f: f["wage"]):
        steps = [r["step_pct"] for ls in build_ladders(rows, wage).values() for l in ls for r in l["rungs"] if "step_pct" in r]
        return {"median": round(statistics.median(steps), 1), "steps": len(steps)}
    steps20 = [s for _, s in steps_of(build_ladders(filings, min_rung=20))]
    median_step_min20 = {"median": round(statistics.median(steps20), 1), "steps": len(steps20)}
    new_ids = step_ids(build_ladders([f for f in filings if f["new_employment"]]))
    robustness = [
        {"variant": "As published", **median_step(filings)},
        {"variant": "Certified only (drop Certified - Withdrawn)", **median_step([f for f in filings if f["status"] == "Certified"])},
        {"variant": "Midpoint of the wage range where its top passes validation", **median_step(filings, lambda f: (f["wage"] + f["wage_to"]) / 2 if f["wage_to"] else f["wage"])},
        {"variant": "Salaried filings only (drop hourly)", **median_step([f for f in filings if f["wage_unit"] != "Hour"])},
        {"variant": "Single-position cases only", **median_step([f for f in filings if f["positions"] == 1])},
        {"variant": "Drop amended petitions", **median_step([f for f in filings if not f["amended"]])},
        {"variant": "New employment only", "median": round(statistics.median(new_ids.values()), 1), "steps": len(new_ids),
         "same_steps_as_published": round(statistics.median([base_ids[k] for k in new_ids if k in base_ids]), 1),
         "same_steps_n": sum(k in base_ids for k in new_ids)},
        {"variant": "Drop filings equal to the reported prevailing wage", **median_step([f for f in filings if not f["at_prevailing"]])},
        {"variant": "Drop filings above three times the reported prevailing wage", **median_step([f for f in filings if not far_above(f)])},
        {"variant": "Single-worksite cases only", **median_step([f for f in filings if f["worksites"] == 1])},
        {"variant": "Rungs need 20 filings, not 10", **median_step_min20},
        {"variant": "Both rungs in the same first-listed worksite city", "median": round(statistics.median([s for _, s in city_steps]), 1), "steps": len(city_steps)},
        {"variant": "Same city, single-worksite cases only", "median": round(statistics.median([s for _, s in city_single]), 1), "steps": len(city_single)},
        {"variant": "Consecutive numbered levels only", "median": round(statistics.median(numbered), 1), "steps": len(numbered)},
        {"variant": "Drop steps below −10% or above 60%", "median": round(statistics.median([x for x in all_steps if -10 <= x <= 60]), 1),
         "steps": sum(-10 <= x <= 60 for x in all_steps)},
    ]

    q1, med, q3 = statistics.quantiles(all_steps, n=4, method="inclusive")
    # Ladder against the wage floor: summary for the page, points for the figure.
    gaps = [g["wage_step"] - g["floor_step"] for g in grid]
    by_floor = sorted(grid, key=lambda g: g["at_floor"])
    thirds = [by_floor[k * len(grid) // 3:(k + 1) * len(grid) // 3] for k in range(3)]
    grid_summary = {
        "steps": len(grid),
        "wage_step_median": round(statistics.median([g["wage_step"] for g in grid]), 1),
        "floor_step_median": round(statistics.median([g["floor_step"] for g in grid]), 1),
        "correlation": round(statistics.correlation([g["wage_step"] for g in grid], [g["floor_step"] for g in grid]), 2),
        "gap_median": round(statistics.median(gaps), 1),
        "abs_gap_median": round(statistics.median([abs(x) for x in gaps]), 1),
        "within_5_points_share": round(sum(abs(x) <= 5 for x in gaps) / len(gaps) * 100, 1),
        "steps_all_at_floor": sum(g["at_floor"] == 1 for g in grid),
        "by_share_at_floor": [{"at_floor_from": round(t[0]["at_floor"] * 100), "at_floor_to": round(t[-1]["at_floor"] * 100), "steps": len(t),
                               "wage_step_median": round(statistics.median([g["wage_step"] for g in t]), 1),
                               "floor_step_median": round(statistics.median([g["floor_step"] for g in t]), 1),
                               "abs_gap_median": round(statistics.median([abs(g["wage_step"] - g["floor_step"]) for g in t]), 1),
                               "within_5_points_share": round(sum(abs(g["wage_step"] - g["floor_step"]) <= 5 for g in t) / len(t) * 100, 1)}
                              for t in thirds],
    }
    json.dump([[g["floor_step"], g["wage_step"], g["at_floor"]] for g in grid], (OUT / "grid.json").open("w"), separators=(",", ":"))
    on_ladder = sum(e[1] for e in employers)
    hist = collections.Counter(max(-20, min(80, int(s // 5) * 5)) for s in all_steps)
    for edge in range(-20, 85, 5):
        hist.setdefault(edge, 0)
    meta = {
        "sources": sources, "filter_counts": counts,
        "thresholds": {"min_title_filings": MIN_TITLE_FILINGS, "min_ranked_filings": MIN_RANKED_FILINGS, "min_rung_filings": MIN_RUNG_FILINGS, "min_rungs": MIN_RUNGS},
        "status_counts": dict(collections.Counter(f["status"] for f in filings)),
        "wage_level_reported_share": round(sum(1 for f in filings if f["pw_level"] in PW_LEVELS) / len(filings) * 100, 1),
        "totals": {"filings": len(filings), "employers": len(display), "titles": len(titles),
                   "ladder_employers": len(employers), "shared_families": len(shared), "ladders": sum(e[2] for e in employers), "steps": len(all_steps)},
        "steps": {"p25": round(q1, 1), "median": round(med, 1), "p75": round(q3, 1), "median_interval_95": median_interval(keyed_steps),
                  "share_negative": round(sum(s < 0 for s in all_steps) / len(all_steps) * 100, 1),
                  "share_flagged": round(sum(not -10 <= s <= 60 for s in all_steps) / len(all_steps) * 100, 1),
                  "histogram_5pt_bins": sorted(hist.items())},
        "range_filings_share": round(sum(1 for f in filings if f["range_filed"]) / len(filings) * 100, 1),
        "robustness": robustness,
        "at_prevailing_share": round(sum(1 for f in filings if f["at_prevailing"]) / len(filings) * 100, 1),
        "far_above_prevailing": sum(1 for f in filings if far_above(f)),
        "multi_worksite_share": round(sum(1 for f in filings if f["worksites"] > 1) / len(filings) * 100, 1),
        "grid": grid_summary, "spread": spread,
        "coverage": {"filings_on_a_ladder_share": round(on_ladder / len(filings) * 100, 1),
                     "two_rung_ladders_share": round(sum(len(l["rungs"]) == 2 for ls in all_ladders.values() for l in ls) / sum(e[2] for e in employers) * 100, 1)},
        "level_order_check": order_check,
        "level_order_check_above_prevailing": order_check_above,
    }
    json.dump(meta, (OUT / "meta.json").open("w"), indent=1)
    method_doc.write(meta, ROOT / "docs/METHOD.md")
    print(json.dumps({k: meta[k] for k in ("filter_counts", "totals", "steps")}, indent=1))


if __name__ == "__main__":
    main()
