"""Write docs/METHOD.md from the build record, so the document cannot drift from the numbers.

Called at the end of pipeline.build. Every figure in METHOD.md is read from site/data/meta.json;
the prose around the figures lives here.
"""
from __future__ import annotations

from pathlib import Path


def _pct(x: float) -> str:
    return f"{x:.1f}%"


def _order_table(c: dict) -> str:
    tested = c["agree"] + c["tie"] + c["disagree"]
    rows = [("Upper rung has the higher average wage level", c["agree"]), ("No difference (within 0.05)", c["tie"]),
            ("Upper rung has the lower average wage level", c["disagree"])]
    body = "".join(f"| {label} | {n} | {n / tested * 100:.1f}% |\n" for label, n in rows)
    return f"| Result | Steps | Share |\n|---|---:|---:|\n{body}\n{c['untested']} steps could not be tested.\n"


def write(meta: dict, path: Path) -> None:
    t, fc, st, g, sp, cov = meta["totals"], meta["filter_counts"], meta["steps"], meta["grid"], meta["spread"], meta["coverage"]
    th, status = meta["thresholds"], meta["status_counts"]
    sources = "".join(f"| `{s['file']}` | {s['rows']:,} | {s['bytes']:,} | `{s['sha256']}` |\n" for s in meta["sources"])
    robustness = ""
    for r in meta["robustness"]:
        note = f" (those {r['same_steps_n']} steps as published: {_pct(r['same_steps_as_published'])})" if "same_steps_n" in r else ""
        robustness += f"| {r['variant']}{note} | {r['steps']} | {_pct(r['median'])} |\n"
    thirds = "".join(
        f"| {x['at_floor_from']}% to {x['at_floor_to']}% | {x['steps']} | {_pct(x['wage_step_median'])} | {_pct(x['floor_step_median'])} "
        f"| {x['abs_gap_median']:.1f} | {_pct(x['within_5_points_share'])} |\n" for x in g["by_share_at_floor"])
    ci = st["median_interval_95"]

    path.write_text(encoding="utf-8", data=f"""# Method

This file is written by `pipeline/method_doc.py` from `site/data/meta.json` each time the build runs. Its numbers are the build's numbers.

## Source

Labor Condition Application (LCA) disclosure data, fiscal year 2026 (October 2025 to September 2026), U.S. Department of Labor, Office of Foreign Labor Certification.
Page: https://www.dol.gov/agencies/eta/foreign-labor/performance
Record layout: `LCA_Record_Layout_FY2026_Q4.pdf` on the same page.

The fiscal year is the year of the Department's decision, not of the employer's filing. The files hold every case decided in the year.

| File | Rows | Bytes | SHA-256 |
|---|---:|---:|---|
{sources}
Downloaded 2026-11-25 through a browser; dol.gov refuses scripted downloads.

## Filters, in order

| Step | Rows |
|---|---:|
| Rows read | {fc['rows_read']:,} |
| Duplicate case number | −{fc.get('dropped_duplicate_case', 0):,} |
| Status other than Certified or Certified - Withdrawn | −{fc['dropped_not_certified']:,} |
| Not a full-time position | −{fc['dropped_part_time']:,} |
| Annual wage outside $20,000 to $2,000,000, or unknown pay unit | −{fc['dropped_wage_implausible']:,} |
| No usable job title or employer | −{fc['dropped_no_title_or_employer']:,} |
| **Kept** | **{fc['kept']:,}** |

Of the kept cases, {status['Certified']:,} are Certified and {status['Certified - Withdrawn']:,} are Certified - Withdrawn (certified, then withdrawn by the employer).

## Definitions

- **Wage**: `WAGE_RATE_OF_PAY_FROM` converted to a year using `WAGE_UNIT_OF_PAY` (Hour × 2,080, Week × 52, Bi-Weekly × 26, Month × 12), rounded half up to the dollar. Where a range is filed this is its bottom.
- **Employer**: grouped by `EMPLOYER_FEIN` (by normalized name when the FEIN is missing). Shown under its most common spelling; names filed in capitals are shown in title case. In `data/work/filings.parquet` and on the site, a project-made ID (E and a number, in the order employers first appear in the files) stands in for the tax ID; two employers that share a name are shown with it.
- **Title, family, level**: `JOB_TITLE` parsed by `pipeline/rules.py::parse_title` into a normalized title. Text in parentheses is dropped. Text after " - " is dropped unless it is a level, or unless the text before the dash names no job and the text after it does, in which case the two are joined. A seniority word at the start or end, or a number 1 to 6 (roman or arabic), is the level; the rest is the family. Titles that end in "of Staff" or "Technical Staff" are kept whole.
- **Position page**: a normalized title with at least {th['min_title_filings']} filings and at least two employers with {th['min_ranked_filings']} or more filings each, so that a ranking exists. An employer is listed for a title with {th['min_ranked_filings']} or more filings. Unless the reader chooses a minimum, the page uses 10 where that ranks at least two employers at the worksite shown, and {th['min_ranked_filings']} otherwise.
- **Rung**: a level with at least {th['min_rung_filings']} filings at one employer in one family. Where a numbered level of the family itself qualifies as a rung at that employer, titles with no number and no seniority word are left off that ladder, because they could sit anywhere on the numbered scale. A numbered title with fewer than {th['min_rung_filings']} filings does not trigger this.
- **Ladder**: at least {th['min_rungs']} rungs, ordered first by seniority word (Junior, Associate, none, Senior, Lead, Staff, Senior Staff, Principal, Senior Principal, Distinguished) and then by number within the same word. A numbered title with no seniority word ("Engineer 3") therefore sits below "Senior Engineer". The order is one fixed rule, not each employer's own scheme.
- **Step**: median wage of the upper rung ÷ median wage of the lower rung − 1, in percent to one decimal. Steps below −10% or above 60% are marked for review ({_pct(st['share_flagged'])} of steps); the mark is a threshold, not a finding about the cause.
- **New employment**: a case that requests at least one new-employment position (`NEW_EMPLOYMENT` above zero).
- **Quartiles**: inclusive method (linear interpolation), the same in the pipeline and in the browser.

## Headline numbers

{t['filings']:,} filings, {t['employers']:,} employers, {t['titles']:,} position pages, {t['ladders']} ladders at {t['ladder_employers']} employers, {t['steps']} steps.
Step between neighboring rungs: 25th percentile {_pct(st['p25'])}, median {_pct(st['median'])}, 75th percentile {_pct(st['p75'])}. Negative steps: {_pct(st['share_negative'])}.

The median step has an employer-resampling interval of {_pct(ci[0])} to {_pct(ci[1])} (95%; 2,000 resamples of employers with replacement, fixed seed, `median_interval`). The interval is conditional on the ladders that qualify in this year's filings: it holds the parsed level order, the rungs and their medians fixed, and every step has one vote, so an employer with many steps counts many times.

{_pct(cov['filings_on_a_ladder_share'])} of kept filings sit on a ladder, and {_pct(cov['two_rung_ladders_share'])} of ladders have two rungs.

## Robustness of the median step

Each row rebuilds or re-measures the steps under a different choice (`pipeline/build.py`, `robustness`). Rows that restrict the filings also change which steps qualify, so the count of steps differs by row.

| Choice | Steps | Median step |
|---|---:|---:|
{robustness}
The two same-city rows re-measure each step among filings whose first-listed worksite is one city: the city that maximizes the smaller of the two rungs' filing counts, with five or more on each rung and ties going to the first city alphabetically (`within_city_steps`). "Consecutive numbered levels only" keeps steps such as Engineer 2 to Engineer 3 under the same seniority word, which do not depend on the fixed order of seniority words (`numbered_neighbour_steps`).

## Ladder against the reported prevailing wage

Each filing reports a prevailing wage (`PREVAILING_WAGE`, annualized the same way as the offered wage). The employer must pay at least the higher of that wage and its own actual wage for comparable workers (20 CFR 655.731); the files report only the prevailing wage. {_pct(meta['at_prevailing_share'])} of kept filings offer a wage equal to the reported prevailing wage after annualizing and rounding to the dollar. Most reported prevailing wages come from the Department's wage levels; some come from surveys or union contracts.

For each step with at least 5 prevailing wages on both rungs, the step is rebuilt from the median prevailing wage of each rung (`grid_comparison`) and set beside the offered-wage step.

| | |
|---|---:|
| Steps compared | {g['steps']} |
| Median step in the offered wage | {_pct(g['wage_step_median'])} |
| Median step in the prevailing wage | {_pct(g['floor_step_median'])} |
| Correlation across steps | {g['correlation']:.2f} |
| Median difference (offered minus prevailing) | {g['gap_median']:.1f} points |
| Median absolute difference | {g['abs_gap_median']:.1f} points |
| Steps within 5 points of each other | {_pct(g['within_5_points_share'])} |
| Steps where every filing on both rungs equals its prevailing wage | {g['steps_all_at_floor']} |

By the share of the two rungs' filings equal to the prevailing wage, in thirds:

| Filings equal to the prevailing wage | Steps | Median offered step | Median prevailing step | Median absolute difference, points | Within 5 points |
|---|---:|---:|---:|---:|---:|
{thirds}
Reading: the two medians are close in every third, but step by step the agreement is tight only in the third with the largest share of filings equal to the prevailing wage, where it is partly mechanical. Elsewhere a typical step differs from its prevailing-wage step by several points. A reported prevailing wage depends on wage level, occupation and place, and this comparison holds none of them fixed, so agreement can reflect any of the three. The filings cannot separate a wage floor that shapes what employers file from pay differences that both numbers follow; a comparison with payroll would be a first check, not identification.

## Spread inside a rung

- Inside a rung, the middle half of filed wages spans {_pct(sp['rung_spread_median'])} (75th percentile over 25th, median across {sp['rungs']:,} rungs).
- In the median ladder, {_pct(sp['between_share'][1])} of the variance of log wages lies between rungs (middle half of ladders: {_pct(sp['between_share'][0])} to {_pct(sp['between_share'][2])}; {sp['ladders']} ladders with any variation; `spread_summary`).

## Check on level order

Levels are parsed from job titles. As an external check, each filing's `PW_WAGE_LEVEL` (I to IV, assigned by the employer under Department of Labor rules; reported on {_pct(meta['wage_level_reported_share'])} of kept filings) is averaged per rung. The ladders are not built from this field. For each step with at least 5 wage levels filed on both rungs (`level_order_check`):

{_order_table(meta['level_order_check'])}
The check is not fully independent of the wage: for a filing equal to its reported prevailing wage, the wage usually follows from the wage level. The same check using only filings above the prevailing wage:

{_order_table(meta['level_order_check_above_prevailing'])}
## Limits

1. Visa filings only. The data over-represents technology, finance, consulting, medicine and universities, and says nothing about employers that do not sponsor.
2. A filing is an attestation, not a payroll record. The employer attests to pay at least the stated wage; the form asks for the bottom of any range; a case requests positions, not people, and one worker can appear on several cases; a certified filing is not a petition, a visa or a hire. Filings include extensions and amended petitions. (Source: Form ETA-9035CP general instructions.)
3. Base wage only. Bonus and equity are not reported.
4. {_pct(meta['range_filings_share'])} of kept filings state a wage range, and the bottom is used. Range filing differs by employer and by job, so a figure built from range filings is a lower bound in a way that a figure built from single wages is not. The site marks a row or ladder where at least half of the filings shown state a range.
5. {_pct(meta['at_prevailing_share'])} of kept filings equal the reported prevailing wage. See the section above.
6. A step is cross-sectional. It compares two groups of filings at two levels in the same year, not one person before and after promotion. In the one firm studied by Baker, Gibbs and Holmstrom (1994, Table VI), gaps in average salary between adjacent levels were several times the wage-growth premium earned on promotion.
7. {_pct(meta['multi_worksite_share'])} of kept filings list more than one worksite and the pipeline reads the first-listed city. Levels at one employer can also be filed in different cities. See the same-city rows of the robustness table.
8. A rung needs {th['min_rung_filings']} filings, so a step can skip a level that exists but is rarely filed.
9. Steps below −10% or above 60% are marked for review. The pipeline does not establish why a marked step is large or negative; a skipped level, a title the employer orders differently from the fixed rule, and a different mix of places on the two rungs are all possible.
10. Title parsing is rule-based and imperfect, and no error rate for the current rules has been measured. The filing list behind each rung shows every title as filed. An employer has a ladder only where two levels of one family each reach {th['min_rung_filings']} filings, so many large employers that use level words have none.
11. Legal entities of one corporate group have different FEINs and are separate employers here.
12. {meta['far_above_prevailing']:,} kept filings state a wage more than three times their own reported prevailing wage. Some are yearly amounts filed with a monthly or biweekly unit, which annualizing multiplies by 12 or 26. They are kept as filed, and the filing list behind a rung shows them. A median is not moved by a few such values; the robustness table drops them.
13. Disclosure. The filings are public records published by the Department of Labor with employer names. The site adds no worker names. Tables, filing lists and downloads on the page show a group only when it has at least {th['min_ranked_filings']} filings ({th['min_rung_filings']} for a rung). The JSON files the page loads also hold smaller groups inside the titles and ladders they cover. `data/work/filings.parquet` is the complete set of kept cases.
14. One fiscal year. H-1B rules changed during FY2026, and one year of filings cannot separate those changes from normal patterns.
""")
