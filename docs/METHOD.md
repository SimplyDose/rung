# Method

This file is written by `pipeline/method_doc.py` from `site/data/meta.json` each time the build runs. Its numbers are the build's numbers.

## Source

Labor Condition Application (LCA) disclosure data, fiscal year 2026 (October 2025 to September 2026), U.S. Department of Labor, Office of Foreign Labor Certification.
Page: https://www.dol.gov/agencies/eta/foreign-labor/performance
Record layout: `LCA_Record_Layout_FY2026_Q4.pdf` on the same page.

The fiscal year is the year of the Department's decision, not of the employer's filing. The files hold every case decided in the year.

| File | Rows | Bytes | SHA-256 |
|---|---:|---:|---|
| `LCA_Disclosure_Data_FY2026_Q1.xlsx` | 82,477 | 60,623,403 | `f0ddd57b2ccd668dba774b73060c26ea5a2dffbd21d6073b42df1bc291660727` |
| `LCA_Disclosure_Data_FY2026_Q2.xlsx` | 121,912 | 81,161,043 | `f83934abf4c9d7d58380def574dbbc153769dbfd5340c60870dcca8583843eb5` |
| `LCA_Disclosure_Data_FY2026_Q3.xlsx` | 230,263 | 122,427,255 | `9bb7750ad32762b132f939e935052ba162c0979a578e97e42d1366c5e1308da3` |
| `LCA_Disclosure_Data_FY2026_Q4.xlsx` | 119,207 | 80,152,538 | `525a090def156e650a33797dde22bcb2307f51bf6b1b46a52ef84cb01af67c03` |

Downloaded 2026-11-25 through a browser; dol.gov refuses scripted downloads.

## Filters, in order

| Step | Rows |
|---|---:|
| Rows read | 553,859 |
| Duplicate case number | −0 |
| Status other than Certified or Certified - Withdrawn | −12,115 |
| Not a full-time position | −10,815 |
| Annual wage outside $20,000 to $2,000,000, or unknown pay unit | −413 |
| No usable job title or employer | −252 |
| **Kept** | **530,264** |

Of the kept cases, 494,626 are Certified and 35,638 are Certified - Withdrawn (certified, then withdrawn by the employer).

## Definitions

- **Wage**: `WAGE_RATE_OF_PAY_FROM` converted to a year using `WAGE_UNIT_OF_PAY` (Hour × 2,080, Week × 52, Bi-Weekly × 26, Month × 12), rounded half up to the dollar. Where a range is filed this is its bottom.
- **Employer**: grouped by `EMPLOYER_FEIN` (by normalized name when the FEIN is missing). Shown under its most common spelling; names filed in capitals are shown in title case. In `data/work/filings.parquet` and on the site, a project-made ID (E and a number, in the order employers first appear in the files) stands in for the tax ID; two employers that share a name are shown with it.
- **Title, family, level**: `JOB_TITLE` parsed by `pipeline/rules.py::parse_title` into a normalized title. Text in parentheses is dropped. Text after " - " is dropped unless it is a level, or unless the text before the dash names no job and the text after it does, in which case the two are joined. A seniority word at the start or end, or a number 1 to 6 (roman or arabic), is the level; the rest is the family. Titles that end in "of Staff" or "Technical Staff" are kept whole.
- **Position page**: a normalized title with at least 30 filings and at least two employers with 5 or more filings each, so that a ranking exists. An employer is listed for a title with 5 or more filings. Unless the reader chooses a minimum, the page uses 10 where that ranks at least two employers at the worksite shown, and 5 otherwise.
- **Rung**: a level with at least 10 filings at one employer in one family. Where a numbered level of the family itself qualifies as a rung at that employer, titles with no number and no seniority word are left off that ladder, because they could sit anywhere on the numbered scale. A numbered title with fewer than 10 filings does not trigger this.
- **Ladder**: at least 2 rungs, ordered first by seniority word (Junior, Associate, none, Senior, Lead, Staff, Senior Staff, Principal, Senior Principal, Distinguished) and then by number within the same word. A numbered title with no seniority word ("Engineer 3") therefore sits below "Senior Engineer". The order is one fixed rule, not each employer's own scheme.
- **Step**: median wage of the upper rung ÷ median wage of the lower rung − 1, in percent to one decimal. Steps below −10% or above 60% are marked for review (2.6% of steps); the mark is a threshold, not a finding about the cause.
- **New employment**: a case that requests at least one new-employment position (`NEW_EMPLOYMENT` above zero).
- **Quartiles**: inclusive method (linear interpolation), the same in the pipeline and in the browser.

## Headline numbers

530,264 filings, 59,048 employers, 828 position pages, 541 ladders at 271 employers, 740 steps.
Step between neighboring rungs: 25th percentile 11.8%, median 17.1%, 75th percentile 23.6%. Negative steps: 4.5%.

The median step has an employer-resampling interval of 16.2% to 18.0% (95%; 2,000 resamples of employers with replacement, fixed seed, `median_interval`). The interval is conditional on the ladders that qualify in this year's filings: it holds the parsed level order, the rungs and their medians fixed, and every step has one vote, so an employer with many steps counts many times.

14.9% of kept filings sit on a ladder, and 70.2% of ladders have two rungs.

## Robustness of the median step

Each row rebuilds or re-measures the steps under a different choice (`pipeline/build.py`, `robustness`). Rows that restrict the filings also change which steps qualify, so the count of steps differs by row.

| Choice | Steps | Median step |
|---|---:|---:|
| As published | 740 | 17.1% |
| Certified only (drop Certified - Withdrawn) | 686 | 17.3% |
| Midpoint of the wage range where its top passes validation | 740 | 17.2% |
| Salaried filings only (drop hourly) | 724 | 17.1% |
| Single-position cases only | 685 | 17.0% |
| Drop amended petitions | 604 | 17.0% |
| New employment only (those 153 steps as published: 18.7%) | 153 | 19.6% |
| Drop filings equal to the reported prevailing wage | 473 | 17.7% |
| Drop filings above three times the reported prevailing wage | 738 | 17.1% |
| Single-worksite cases only | 380 | 17.1% |
| Rungs need 20 filings, not 10 | 312 | 17.9% |
| Both rungs in the same first-listed worksite city | 556 | 16.9% |
| Same city, single-worksite cases only | 293 | 16.6% |
| Consecutive numbered levels only | 190 | 16.6% |
| Drop steps below −10% or above 60% | 721 | 17.1% |

The two same-city rows re-measure each step among filings whose first-listed worksite is one city: the city that maximizes the smaller of the two rungs' filing counts, with five or more on each rung and ties going to the first city alphabetically (`within_city_steps`). "Consecutive numbered levels only" keeps steps such as Engineer 2 to Engineer 3 under the same seniority word, which do not depend on the fixed order of seniority words (`numbered_neighbour_steps`).

## Ladder against the reported prevailing wage

Each filing reports a prevailing wage (`PREVAILING_WAGE`, annualized the same way as the offered wage). The employer must pay at least the higher of that wage and its own actual wage for comparable workers (20 CFR 655.731); the files report only the prevailing wage. 32.8% of kept filings offer a wage equal to the reported prevailing wage after annualizing and rounding to the dollar. Most reported prevailing wages come from the Department's wage levels; some come from surveys or union contracts.

For each step with at least 5 prevailing wages on both rungs, the step is rebuilt from the median prevailing wage of each rung (`grid_comparison`) and set beside the offered-wage step.

| | |
|---|---:|
| Steps compared | 740 |
| Median step in the offered wage | 17.1% |
| Median step in the prevailing wage | 18.4% |
| Correlation across steps | 0.65 |
| Median difference (offered minus prevailing) | 0.0 points |
| Median absolute difference | 5.2 points |
| Steps within 5 points of each other | 48.8% |
| Steps where every filing on both rungs equals its prevailing wage | 43 |

By the share of the two rungs' filings equal to the prevailing wage, in thirds:

| Filings equal to the prevailing wage | Steps | Median offered step | Median prevailing step | Median absolute difference, points | Within 5 points |
|---|---:|---:|---:|---:|---:|
| 0% to 6% | 246 | 16.9% | 18.9% | 8.3 | 32.9% |
| 6% to 46% | 247 | 17.0% | 20.1% | 7.8 | 35.2% |
| 46% to 100% | 247 | 17.4% | 17.3% | 0.0 | 78.1% |

Reading: the two medians are close in every third, but step by step the agreement is tight only in the third with the largest share of filings equal to the prevailing wage, where it is partly mechanical. Elsewhere a typical step differs from its prevailing-wage step by several points. A reported prevailing wage depends on wage level, occupation and place, and this comparison holds none of them fixed, so agreement can reflect any of the three. The filings cannot separate a wage floor that shapes what employers file from pay differences that both numbers follow; a comparison with payroll would be a first check, not identification.

## Spread inside a rung

- Inside a rung, the middle half of filed wages spans 13.5% (75th percentile over 25th, median across 1,281 rungs).
- In the median ladder, 39.5% of the variance of log wages lies between rungs (middle half of ladders: 20.2% to 58.4%; 540 ladders with any variation; `spread_summary`).

## Check on level order

Levels are parsed from job titles. As an external check, each filing's `PW_WAGE_LEVEL` (I to IV, assigned by the employer under Department of Labor rules; reported on 89.4% of kept filings) is averaged per rung. The ladders are not built from this field. For each step with at least 5 wage levels filed on both rungs (`level_order_check`):

| Result | Steps | Share |
|---|---:|---:|
| Upper rung has the higher average wage level | 633 | 90.2% |
| No difference (within 0.05) | 41 | 5.8% |
| Upper rung has the lower average wage level | 28 | 4.0% |

38 steps could not be tested.

The check is not fully independent of the wage: for a filing equal to its reported prevailing wage, the wage usually follows from the wage level. The same check using only filings above the prevailing wage:

| Result | Steps | Share |
|---|---:|---:|
| Upper rung has the higher average wage level | 478 | 90.9% |
| No difference (within 0.05) | 24 | 4.6% |
| Upper rung has the lower average wage level | 24 | 4.6% |

214 steps could not be tested.

## Limits

1. Visa filings only. The data over-represents technology, finance, consulting, medicine and universities, and says nothing about employers that do not sponsor.
2. A filing is an attestation, not a payroll record. The employer attests to pay at least the stated wage; the form asks for the bottom of any range; a case requests positions, not people, and one worker can appear on several cases; a certified filing is not a petition, a visa or a hire. Filings include extensions and amended petitions. (Source: Form ETA-9035CP general instructions.)
3. Base wage only. Bonus and equity are not reported.
4. 31.0% of kept filings state a wage range, and the bottom is used. Range filing differs by employer and by job, so a figure built from range filings is a lower bound in a way that a figure built from single wages is not. The site marks a row or ladder where at least half of the filings shown state a range.
5. 32.8% of kept filings equal the reported prevailing wage. See the section above.
6. A step is cross-sectional. It compares two groups of filings at two levels in the same year, not one person before and after promotion. In the one firm studied by Baker, Gibbs and Holmstrom (1994, Table VI), gaps in average salary between adjacent levels were several times the wage-growth premium earned on promotion.
7. 40.9% of kept filings list more than one worksite and the pipeline reads the first-listed city. Levels at one employer can also be filed in different cities. See the same-city rows of the robustness table.
8. A rung needs 10 filings, so a step can skip a level that exists but is rarely filed.
9. Steps below −10% or above 60% are marked for review. The pipeline does not establish why a marked step is large or negative; a skipped level, a title the employer orders differently from the fixed rule, and a different mix of places on the two rungs are all possible.
10. Title parsing is rule-based and imperfect, and no error rate for the current rules has been measured. The filing list behind each rung shows every title as filed. An employer has a ladder only where two levels of one family each reach 10 filings, so many large employers that use level words have none.
11. Legal entities of one corporate group have different FEINs and are separate employers here.
12. 3,458 kept filings state a wage more than three times their own reported prevailing wage. Some are yearly amounts filed with a monthly or biweekly unit, which annualizing multiplies by 12 or 26. They are kept as filed, and the filing list behind a rung shows them. A median is not moved by a few such values; the robustness table drops them.
13. Disclosure. The filings are public records published by the Department of Labor with employer names. The site adds no worker names. Tables, filing lists and downloads on the page show a group only when it has at least 5 filings (10 for a rung). The JSON files the page loads also hold smaller groups inside the titles and ladders they cover. `data/work/filings.parquet` is the complete set of kept cases.
14. One fiscal year. H-1B rules changed during FY2026, and one year of filings cannot separate those changes from normal patterns.
