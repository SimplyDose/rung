# Rung

**Live site: https://simplydose.github.io/rung/**

What does the next job level pay, and which employers pay more for the same position?

Rung answers that from public records. It is a static website built from 530,264 Labor Condition Applications, the wage filings U.S. employers make for H-1B, H-1B1 and E-3 workers. It uses the full-time filings the Department of Labor decided in fiscal year 2026 with the status Certified or Certified - Withdrawn.

The raw files had 553,859 rows. Four recorded filters removed 23,595 of them: 12,115 not certified, 10,815 part-time, 413 with an implausible wage and 252 with no job title or employer. Employer names and job titles are free text, so the same employer and the same job appear under many spellings; `pipeline/rules.py` groups them, and `tests/test_rules.py` checks those rules against known answers.

![The Rung home page: one line for each employer and job family, with one ladder's levels and pay steps labeled](docs/assets/rung.png)

It shows three things:

1. **Positions.** For a normalized job title and a worksite, employers ranked by the median base wage they filed.
2. **Ladders.** For an employer and a job family, each level as a rung, with the percentage pay step from one level to the next.
3. **Pay-range laws.** Across 3,597,474 filings received from October 2019 to June 2026, what changed in employers' filings around the start of state and city laws requiring pay information in job postings ([docs/LAWS.md](docs/LAWS.md)).

Every rung, and every employer row under Positions, opens the list of filings behind it, by Department of Labor case number.

Headline result: across 740 steps between neighboring levels at 271 employers, the median step is 17.1% (middle half 11.8% to 23.6%). Rebuilt from the prevailing wage reported on the same filings, the median step is 18.4%.

## Reproduce every number

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt   # pinned versions
.venv/bin/python -m pipeline.build         # about 40 seconds; rewrites site/data and docs/METHOD.md
.venv/bin/python -m pipeline.law_study     # about 2 minutes; rewrites site/data/laws.json and docs/LAWS.md
.venv/bin/python -m pytest -q tests        # rule tests, plus checks of the built data
python3 -m http.server 8791 --directory site
```

No `uv`? Use `python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt` for the first two lines.

**From a clone alone.** The repository includes `data/work/filings.parquet`, the 530,264 kept filings after the filters, and `data/work/sources.json`, the file hashes and the count each filter removed. With only those, the build re-parses every job title and reproduces every file under `site/data/` except `laws.json`, which the law study rebuilds from its own committed counts (below).

**The law study.** `.venv/bin/python -m pipeline.law_study` rewrites `site/data/laws.json` and `docs/LAWS.md` from the committed `data/work/law_cells.parquet` (filings counted by place, quarter, employer, occupation and worksite count for fiscal years 2020 to 2026) and `data/work/law_panel_stats.json`. To rebuild those counts from the raw files, also download the fiscal year 2020 to 2025 files (24 files, about 2.4 GB) into `data/raw/` and run `.venv/bin/python -m pipeline.panel` (about 5 minutes) first. File hashes and filter counts by year are in `data/work/panel_sources.json`.

**From the raw files.** To rerun the filters themselves, download `LCA_Disclosure_Data_FY2026_Q1.xlsx` to `Q4.xlsx` (344 MB) from the [OFLC performance data page](https://www.dol.gov/agencies/eta/foreign-labor/performance) into `data/raw/`. The build then starts from them, rewrites the parquet file, and the tests in `tests/test_build.py` compare the built data with the raw rows. Compare your files' SHA-256 with the hashes in [docs/METHOD.md](docs/METHOD.md).

Requirements: Python 3.12 and about 3 GB of memory. A clone needs under 1 GB of disk; the raw files for all seven years take about 2.7 GB more. Built and checked on macOS (Apple silicon). The only random draws are seeded bootstraps (the interval on the median step and the intervals in the law study), so every run gives the same output.

## Data availability and provenance

All data are public. Source: U.S. Department of Labor, Employment and Training Administration, Office of Foreign Labor Certification. *LCA Programs (H-1B, H-1B1, E-3) Disclosure Data, Fiscal Years 2020 to 2026, Quarters 1 to 4.* Downloaded November 2026 from https://www.dol.gov/agencies/eta/foreign-labor/performance. Works of the U.S. federal government are in the public domain; the files carry no access restrictions. The Department's record layout on the same page is the data dictionary.

Fields read: `CASE_NUMBER`, `CASE_STATUS`, `RECEIVED_DATE`, `DECISION_DATE`, `SOC_CODE`, `WORKSITE_COUNTY`, `WORKSITE_POSTAL_CODE`, `FULL_TIME_POSITION`, `JOB_TITLE`, `EMPLOYER_NAME`, `EMPLOYER_FEIN`, `WORKSITE_CITY`, `WORKSITE_STATE`, `TOTAL_WORKSITE_LOCATIONS`, `WAGE_RATE_OF_PAY_FROM`, `WAGE_RATE_OF_PAY_TO`, `WAGE_UNIT_OF_PAY`, `PREVAILING_WAGE`, `PW_UNIT_OF_PAY`, `PW_WAGE_LEVEL`, `TOTAL_WORKER_POSITIONS`, `AMENDED_PETITION`, `NEW_EMPLOYMENT`, `VISA_CLASS`.

## Where each number comes from

Read `pipeline/rules.py` first: every number passes through it, and it has no input or output.

| On the site | Computed in | Stored in |
|---|---|---|
| Annual wage, employer grouping, title, family and level | `pipeline/rules.py`: `annualize`, `fein_key`, `employer_key`, `parse_title` | each filing (a project-made employer ID stands in for the tax ID in the published table) |
| Rows read, rows removed by each filter, filings kept | `pipeline/build.py`: `load_raw` | `meta.json` `filter_counts` |
| Rungs, medians, quartiles, step between levels, flags | `pipeline/build.py`: `build_ladders`, `quartiles`; `pipeline/rules.py`: `step_pct` | `ladder/<slug>.json` |
| Median step, middle half, histogram | `pipeline/build.py`: `main` | `meta.json` `steps` |
| "Does the headline depend on how filings are counted?" | `pipeline/build.py`: `main`, `robustness` | `meta.json` `robustness` |
| "The steps track the reported prevailing wage" | `pipeline/build.py`: `grid_comparison` | `meta.json` `grid`, `grid.json` |
| Interval on the median step | `pipeline/build.py`: `median_interval` | `meta.json` `steps.median_interval_95` |
| Spread inside a rung, share of variation between levels | `pipeline/build.py`: `spread_summary` | `meta.json` `spread` |
| Pay-range laws: the single-employer case, employers based in California, the twelve within-employer estimates and their made-up laws | `pipeline/law_study.py`: `study`, `differences`, `effect`, `interval`, `most_influential`, `switch`, `based_switches` | `laws.json`, `docs/LAWS.md` |
| "Is the level order right?" | `pipeline/build.py`: `level_order_check` | `meta.json` `level_order_check`, `level_order_check_above_prevailing` |
| Opening figure, all ladders | `pipeline/build.py`: `main` | `ladders.json` |
| One job across employers | `pipeline/build.py`: `main` | `families.json` |
| Employers ranked for a job title | `pipeline/build.py`: `main`; quartiles recomputed in `site/app.js` for the chosen worksite | `title/<slug>.json` |

## Layout

| Path | What it is |
|---|---|
| `pipeline/rules.py` | Pure rules: wage annualization, employer grouping, title and level parsing, step math |
| `pipeline/build.py` | Applies the filters, builds ladders and checks, writes `site/data/` |
| `pipeline/method_doc.py` | Writes `docs/METHOD.md` from the build record |
| `pipeline/panel.py` | Reads all seven years of raw files into one table for the law study |
| `pipeline/law_study.py` | The pay-range law study; writes `site/data/laws.json` and `docs/LAWS.md` |
| `tests/` | Known-answer tests for the rules, and a check of the built data against the raw files |
| `data/work/` | Kept filings, law-study counts and source records, so a clone can rebuild |
| `site/` | The website: plain HTML, CSS and JavaScript, no build step, no dependencies |
| `site/data/meta.json` | Build record: sources, hashes, filter counts, thresholds, headline numbers, checks |
| `requirements.txt` | Pinned Python dependencies |
| `docs/METHOD.md` | Definitions, checks, limits and source hashes; written by the build from `meta.json` |
| `docs/LAWS.md` | The pay-range laws with sources, the study's design and every estimate; written by the study |

## Limits

The filings cover jobs offered to H-1B, H-1B1 and E-3 visa workers. The wage is the minimum an employer attests to pay, not a payroll record, and it is base pay only. A step compares two levels at one point in time and is not one person's raise. The full list is in [docs/METHOD.md](docs/METHOD.md).

## References

Arnold, David, Simon Quach, and Bledi Taska. 2025. "The Impact of Pay Transparency in Job Postings on the Labor Market." NBER Working Paper 34480.

Baker, George, Michael Gibbs, and Bengt Holmstrom. 1994. "The Internal Economics of the Firm: Evidence from Personnel Data." *Quarterly Journal of Economics* 109 (4): 881–919.

Cullen, Zoë. 2024. "Is Pay Transparency Good?" *Journal of Economic Perspectives* 38 (1): 153–80.

Cullen, Zoë, and Ricardo Perez-Truglia. 2022. "How Much Does Your Boss Make? The Effects of Salary Comparisons." *Journal of Political Economy* 130 (3): 766–822.

Jäger, Simon, Christopher Roth, Nina Roussille, and Benjamin Schoefer. 2024. "Worker Beliefs About Outside Options." *Quarterly Journal of Economics* 139 (3): 1505–56.

Code: MIT license. Data: U.S. Department of Labor, public domain.
