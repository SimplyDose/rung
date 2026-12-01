"""Read every year of LCA disclosure data (FY2020 to FY2026) into one table for the law study.

    .venv/bin/python -m pipeline.panel

Reads   data/raw/LCA_Disclosure_Data_FY{2020..2026}_Q{1..4}.xlsx  (unchanged downloads)
Writes  data/work/panel.parquet      one row per kept case, all years
        data/work/panel_sources.json file hashes and the count each filter removed, by fiscal year

This is separate from pipeline.build, which uses FY2026 only and is not changed by it. The filters
are the same ones, in the same order, with one addition: the worksite must be in a U.S. state or
the District of Columbia. The employer tax ID is not in the files before FY2024, so employers are
grouped by normalized name in every year; the tax ID is kept where the files have it, to check that
grouping. An occupation code is kept only when the whole field is a six-digit code (00-0000), with or
without the O*NET extension (.00); anything else is left blank.
"""
from __future__ import annotations

import collections
import datetime
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import python_calamine

import re

from .build import KEEP_STATUS, half_up, sha256
from .rules import annualize, employer_key, fein_key, parse_title

ROOT = Path(__file__).resolve().parents[1]
RAW, WORK = ROOT / "data/raw", ROOT / "data/work"
YEARS = range(2020, 2027)
STATES = set("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA "
             "RI SC SD TN TX UT VT VA WA WV WI WY".split())
STATE_NAMES = {  # some years spell the state out
    "ALABAMA": "AL", "ALASKA": "AK", "ARIZONA": "AZ", "ARKANSAS": "AR", "CALIFORNIA": "CA", "COLORADO": "CO", "CONNECTICUT": "CT",
    "DELAWARE": "DE", "DISTRICT OF COLUMBIA": "DC", "FLORIDA": "FL", "GEORGIA": "GA", "HAWAII": "HI", "IDAHO": "ID", "ILLINOIS": "IL",
    "INDIANA": "IN", "IOWA": "IA", "KANSAS": "KS", "KENTUCKY": "KY", "LOUISIANA": "LA", "MAINE": "ME", "MARYLAND": "MD",
    "MASSACHUSETTS": "MA", "MICHIGAN": "MI", "MINNESOTA": "MN", "MISSISSIPPI": "MS", "MISSOURI": "MO", "MONTANA": "MT", "NEBRASKA": "NE",
    "NEVADA": "NV", "NEW HAMPSHIRE": "NH", "NEW JERSEY": "NJ", "NEW MEXICO": "NM", "NEW YORK": "NY", "NORTH CAROLINA": "NC",
    "NORTH DAKOTA": "ND", "OHIO": "OH", "OKLAHOMA": "OK", "OREGON": "OR", "PENNSYLVANIA": "PA", "RHODE ISLAND": "RI",
    "SOUTH CAROLINA": "SC", "SOUTH DAKOTA": "SD", "TENNESSEE": "TN", "TEXAS": "TX", "UTAH": "UT", "VERMONT": "VT", "VIRGINIA": "VA",
    "WASHINGTON": "WA", "WEST VIRGINIA": "WV", "WISCONSIN": "WI", "WYOMING": "WY",
}


# A six-digit occupation code, optionally with the two-digit O*NET extension ("15-1252" or "15-1252.00").
SOC = re.compile(r"(\d{2}-\d{4})(\.\d{2})?")


def zip5(value) -> str:
    """Five-digit ZIP code as text. A ZIP stored as a number loses its leading zero (7306.0 for 07306); it is restored."""
    if isinstance(value, (int, float)):
        return f"{int(value):05d}" if value else ""
    digits = re.sub(r"\D", "", str(value or "").split("-")[0])
    return digits[:5].zfill(5) if digits else ""


def city_name(value) -> str:
    """Worksite city in title case, without stray punctuation or doubled spaces ("JERSEY CITY," -> "Jersey City")."""
    return " ".join(re.sub(r"[^\w\s'.-]", " ", str(value or "")).split()).strip(" .-").title()


def state_code(value) -> str | None:
    s = str(value or "").strip().upper()
    s = STATE_NAMES.get(s, s)
    return s if s in STATES else None


def as_date(value) -> datetime.date | None:
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    return None


def number(value) -> float | None:
    """A wage cell as a number. Some years store wages as text with commas or a dollar sign."""
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).replace(",", "").replace("$", "").strip())
    except ValueError:
        return None


def read_year(year: int, seen: set) -> tuple[list[dict], list[dict], dict]:
    rows_out, sources, counts = [], [], collections.Counter()
    for quarter in (1, 2, 3, 4):
        name = f"LCA_Disclosure_Data_FY{year}_Q{quarter}.xlsx"
        path = RAW / name
        rows = python_calamine.CalamineWorkbook.from_path(str(path)).get_sheet_by_index(0).iter_rows()
        col = {n: k for k, n in enumerate(next(rows))}
        county = lambda r: str(r[col["WORKSITE_COUNTY"]] or "").strip().upper().removesuffix(" COUNTY") if "WORKSITE_COUNTY" in col else ""
        n_rows = 0
        for r in rows:
            g = lambda k: r[col[k]]
            n_rows += 1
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
            bottom, top, unit = number(g("WAGE_RATE_OF_PAY_FROM")), number(g("WAGE_RATE_OF_PAY_TO")), g("WAGE_UNIT_OF_PAY")
            wage = annualize(bottom, unit)
            if wage is None:
                counts["dropped_wage_implausible"] += 1
                continue
            employer, state, received = str(g("EMPLOYER_NAME") or "").strip(), state_code(g("WORKSITE_STATE")), as_date(g("RECEIVED_DATE"))
            if not employer or parse_title(str(g("JOB_TITLE") or "")) is None:
                counts["dropped_no_title_or_employer"] += 1
                continue
            if state is None or received is None:
                counts["dropped_no_us_worksite_or_date"] += 1
                continue
            counts["kept"] += 1
            wage_top = annualize(top, unit) if top else None
            prevailing = annualize(number(g("PREVAILING_WAGE")), g("PW_UNIT_OF_PAY"))
            rows_out.append({
                "case": g("CASE_NUMBER"), "fiscal_year": year, "received": received, "decided": as_date(g("DECISION_DATE")),
                "employer": employer_key(employer), "employer_name": employer, "fein": fein_key(g("EMPLOYER_FEIN")) if "EMPLOYER_FEIN" in col else "",
                "soc": m.group(1) if (m := SOC.fullmatch(str(g("SOC_CODE") or "").strip())) else "", "state": state,
                "city": city_name(g("WORKSITE_CITY")), "county": county(r), "zip": zip5(g("WORKSITE_POSTAL_CODE")),
                # The number of worksites on the case; None when the file leaves it blank.
                "worksites": int(n) if "TOTAL_WORKSITE_LOCATIONS" in col and (n := number(g("TOTAL_WORKSITE_LOCATIONS"))) else None,
                "wage": half_up(wage),
                "range_filed": bool(top) and top > bottom,
                "wage_top": half_up(wage_top) if wage_top and wage_top > wage else None,
                "prevailing": half_up(prevailing) if prevailing is not None else None,
                "pw_level": g("PW_WAGE_LEVEL") or None, "visa": str(g("VISA_CLASS") or "").strip(),
            })
        url = f"https://www.dol.gov/media/{name}" if year == 2026 else f"https://www.dol.gov/sites/dolgov/files/ETA/oflc/pdfs/{name}"
        sources.append({"file": name, "url": url, "sha256": sha256(path), "bytes": path.stat().st_size, "rows": n_rows})
        print(name, n_rows, flush=True)
    return rows_out, sources, dict(counts)


def main() -> None:
    seen: set = set()
    writer, record = None, {"sources": [], "filter_counts": {}}
    WORK.mkdir(parents=True, exist_ok=True)
    for year in YEARS:   # one year in memory at a time
        rows, sources, counts = read_year(year, seen)
        table = pa.Table.from_pylist(rows)
        if writer is None:
            writer = pq.ParquetWriter(WORK / "panel.parquet", table.schema, compression="zstd")
        writer.write_table(table.cast(writer.schema))
        record["sources"] += sources
        record["filter_counts"][str(year)] = counts
    writer.close()
    json.dump(record, (WORK / "panel_sources.json").open("w"), indent=1)
    print(json.dumps(record["filter_counts"], indent=1))


if __name__ == "__main__":
    main()
