# Pay-range laws in the filings

This file is written by `pipeline/law_study.py` each time the study runs. Its numbers are the study's numbers. Every measurement here is descriptive: it shows what changed in the filings around each law, not why.

## Data

3,597,474 certified, full-time Labor Condition Applications received from 2019 Q4 to 2026 Q2 and decided in fiscal years 2020 to 2026, from the same Department of Labor disclosure files as the rest of the site (`pipeline/panel.py` reads all 28 files; hashes and filter counts by year are in `data/work/panel_sources.json`). The filters match those of the FY2026 build, plus a worksite in a U.S. state or the District of Columbia. Filings received from July 2026 on are left out: the files hold cases decided by September 30, 2026, so that quarter is incomplete. Occupation codes are used only in the six-digit form 00-0000.

Employers are grouped by normalized name in every year, since the files carry no employer tax ID before fiscal year 2024. Where the tax ID exists (1,478,645 filings), 1,323 normalized names cover more than one tax ID (125,982 filings), and 4,682 tax IDs appear under more than one normalized name (389,439 filings). Name grouping therefore both joins and splits some employers.

Outcomes, per filing: whether a wage range is stated (top above bottom); the log of the offered wage (the bottom of any range); the log of the offered wage over the reported prevailing wage. Wage outcomes are reported as log points times 100, close to percent for small values.

## The laws

Each requires pay disclosure in covered job postings: ten states, the District of Columbia and New York City. Coverage differs by law (employer-size thresholds; some accept a fixed pay rate in place of a range), so a single wage in a filing does not by itself mean an employer ignored a law.

| Place | Effective | Law | Source | Checked against |
|---|---|---|---|---|
| Colorado | 2021-01-01 | SB19-085, C.R.S. 8-5-201 | https://cdle.colorado.gov/dlss/equal-pay-for-equal-work-act | official agency page |
| New York City | 2022-11-01 | Local Law 32 of 2022, as amended by Local Law 59 of 2022 | https://www.nyc.gov/site/cchr/media/pay-transparency.page | official agency page |
| California | 2023-01-01 | SB 1162, Labor Code 432.3(c)(3) | https://www.dir.ca.gov/dlse/california_equal_pay_act.htm | official agency page |
| Washington | 2023-01-01 | SB 5761, RCW 49.58.110 | https://app.leg.wa.gov/RCW/default.aspx?cite=49.58.110 | law text read |
| New York State, outside New York City | 2023-09-17 | Labor Law 194-b | https://www.nysenate.gov/legislation/laws/LAB/194-B | law text read |
| Hawaii | 2024-01-01 | Act 203 (2023), HRS 378-2.8 | https://data.capitol.hawaii.gov/hrscurrent/Vol07_Ch0346-0398/HRS0378/HRS_0378-0002_0008.htm | law text read |
| District of Columbia | 2024-06-30 | D.C. Law 25-138 | https://code.dccouncil.gov/us/dc/council/laws/25-138 | law text read |
| Maryland | 2024-10-01 | HB 649 / SB 525 (2024) | https://www.labor.maryland.gov/labor/wages/esswagerangefaq.shtml | official agency page |
| Illinois | 2025-01-01 | Public Act 103-0539, 820 ILCS 112/10(b-25) | https://www.ilga.gov/Legislation/publicacts/view/103-0539 | law text read |
| Minnesota | 2025-01-01 | Minn. Stat. 181.173 | https://www.revisor.mn.gov/statutes/cite/181.173 | law text read |
| New Jersey | 2025-06-01 | S2310, P.L. 2024 c. 91 | https://www.nj.gov/labor/lwdhome/press/2025/20250530_Salary_Ranges.shtml | official agency page |
| Vermont | 2025-07-01 | H.704, Act 155 (2024) | https://legislature.vermont.gov/Documents/2024/Docs/ACTS/ACT155/ACT155%20As%20Enacted.pdf | law text read |

New York City is its own unit, since its law began ten months before New York State's. A New York filing with no county takes the county most often filed with its ZIP code (7,410 filings); 33 still have none, and those in a city that does not settle the question are set aside (30 filings). Worksites in Westchester and Albany counties, Ithaca and Jersey City, which had local laws earlier than their states, are also set aside (46,221 filings). Comparison states are those with no such law in the data: AK, AL, AR, AZ, DE, FL, GA, IA, ID, IN, KS, KY, LA, MI, MO, MS, MT, NC, ND, NE, NH, NM, OK, OR, PA, SC, SD, TN, TX, UT, WI, WV, WY. Massachusetts, Virginia and Maine (posting laws too late to study), Connecticut, Nevada and Rhode Island (a range on request or at a hiring stage) and Ohio (city laws) are neither treated nor compared.

A law's first quarter is the quarter of its date when at least half of that quarter is left, otherwise the next. Where a law date falls inside a quarter, that quarter holds filings from both sides of the law; the robustness table drops it.

| Place | Effective | First quarter | Quarters with data, before / after | Employers matched | In the window | On both sides | Employer-occupation pairs on both sides |
|---|---|---|---|---:|---:|---:|---:|
| Colorado | 2021-01-01 | 2021 Q1 | 5 / 8 | 2,270 | 1,513 | 399 | 502 |
| New York City | 2022-11-01 | 2022 Q4 | 8 / 8 | 3,386 | 2,412 | 784 | 735 |
| California | 2023-01-01 | 2023 Q1 | 8 / 8 | 7,269 | 5,491 | 2,155 | 2,162 |
| Washington | 2023-01-01 | 2023 Q1 | 8 / 8 | 3,301 | 2,382 | 768 | 744 |
| New York State, outside New York City | 2023-09-17 | 2023 Q4 | 8 / 8 | 1,590 | 1,051 | 273 | 281 |
| Hawaii | 2024-01-01 | 2024 Q1 | 8 / 8 | 131 | 81 | 18 | 17 |
| District of Columbia | 2024-06-30 | 2024 Q3 | 8 / 8 | 1,083 | 609 | 162 | 232 |
| Maryland | 2024-10-01 | 2024 Q4 | 8 / 7 | 2,587 | 1,622 | 466 | 532 |
| Illinois | 2025-01-01 | 2025 Q1 | 8 / 6 | 4,819 | 3,316 | 1,138 | 1,531 |
| Minnesota | 2025-01-01 | 2025 Q1 | 8 / 6 | 2,289 | 1,354 | 372 | 519 |
| New Jersey | 2025-06-01 | 2025 Q3 | 8 / 4 | 4,856 | 3,077 | 963 | 1,224 |
| Vermont | 2025-07-01 | 2025 Q3 | 8 / 4 | 112 | 53 | 12 | 12 |

## 1. Inside employers, across places

For each law, each employer, six-digit occupation code and quarter with filings both in the law's place and in comparison states gives one gap (law place minus comparison states), weighted by the smaller of the two filing counts. Gaps are averaged by quarter relative to the law. The effect is the mean of the eight quarters from the law's first quarter on minus the mean of the eight quarters before; at least 4 quarters are needed on each side. The employers behind each quarter's gap can change from quarter to quarter; the fixed-mix check below holds them constant.

Intervals are pointwise 95% intervals from 500 resamples of employers (fixed seed). They hold each quarter's shocks to the place fixed, so they describe which employers happen to file, not uncertainty about the law, and with twelve places and three outcomes some will exclude zero by chance. Made-up laws give a yardstick: each comparison state, measured against the other comparison states at each real law quarter (294 made-up effects; `site/data/laws.json` lists each with its state, quarter and employers). Pooled over every state and quarter, the middle 95% of those (interpolated 2.5th and 97.5th percentiles) runs from -6.4 to +6.1 points for the range share, -5.2 to +7.3 for the offered wage and -6.3 to +2.9 for the wage over the prevailing wage. The pooled spread is wide because small states are noisy: 102 of the 294 made-up laws rest on fewer than 100 employers seen on both sides. So each law is also set beside the made-up laws on its own quarter, which share its calendar. For each law's range-share effect, the table gives how many of those are at least as far from zero on the same side and the span they cover, then the pooled comparison: the share of all made-up effects at least as large in absolute value, and the number at least as far on the same side.

| Place | Range share, points | Same quarter: made-up effects as far on the same side | Same quarter: lowest to highest made-up effect | All quarters: as large either way | All quarters: as far on the same side, of 294 | Offered wage | Wage over prevailing wage |
|---|---|---:|---|---:|---:|---|---|
| Colorado | -0.1 [-2.5, +1.9] | 11 of 33 | -6.6 to +11.7 | 87.1% | 130 | -0.1 [-1.4, +1.3] | -1.7 [-2.5, -1.0] |
| New York City | +0.2 [-0.6, +1.0] | 13 of 33 | -6.8 to +5.7 | 82.7% | 120 | -0.6 [-2.0, +0.9] | -2.3 [-3.4, -1.2] |
| California | +5.8 [+0.4, +14.3] | 0 of 33 | -10.3 to +2.6 | 6.1% | 8 | +0.8 [-1.3, +2.3] | -1.8 [-3.5, -0.3] |
| Washington | -0.1 [-1.1, +1.1] | 17 of 33 | -10.3 to +2.6 | 84.4% | 126 | -0.8 [-3.0, +2.2] | -1.4 [-2.8, +0.4] |
| New York State, outside New York City | -0.4 [-3.6, +2.0] | 17 of 33 | -7.7 to +6.3 | 58.5% | 91 | -0.3 [-2.4, +1.6] | -0.4 [-1.9, +1.1] |
| Hawaii | -0.8 [-4.6, +3.2] | 9 of 33 | -7.7 to +8.2 | 34.4% | 58 | +2.7 [-4.3, +10.6] | +6.5 [+0.7, +12.1] |
| District of Columbia | +1.0 [-0.8, +3.0] | 3 of 33 | -5.6 to +8.3 | 28.9% | 35 | -0.9 [-3.2, +1.3] | -1.0 [-3.4, +1.1] |
| Maryland | +0.7 [-0.6, +2.2] | 5 of 33 | -6.2 to +9.0 | 35.7% | 44 | +0.3 [-1.1, +1.6] | +0.9 [-0.2, +2.0] |
| Illinois | +0.1 [-0.3, +0.6] | 14 of 33 | -6.8 to +10.6 | 87.1% | 126 | -0.5 [-1.2, +0.2] | +0.5 [+0.1, +1.0] |
| Minnesota | -0.2 [-1.2, +0.5] | 9 of 33 | -6.8 to +10.6 | 68.7% | 103 | -1.2 [-2.9, +0.4] | +0.2 [-1.3, +1.3] |
| New Jersey | +0.5 [-0.4, +1.9] | 4 of 30 | -2.2 to +2.2 | 48.6% | 64 | -0.1 [-1.0, +0.9] | +0.6 [0.0, +1.1] |
| Vermont | -3.1 [-6.4, -0.3] | 0 of 30 | -2.2 to +2.2 | 9.9% | 14 | +1.4 [-6.6, +8.3] | +0.2 [-7.7, +5.2] |

Range-share effects that no made-up law on the same quarter matches:

- California: +5.8 points, beyond all 33 made-up laws on its quarter, on 2,155 employers seen on both sides. Without Wal-Mart Associates, Inc. it is +1.7, which 1 of the 33 match or pass.
- Vermont: -3.1 points, beyond all 30 made-up laws on its quarter, on 12 employers seen on both sides. Without LTIMindtree Limited it is -2.1, which 1 of the 30 match or pass.

Robustness of the range-share effect, in points:

| Place | Effect | Without the most influential employer | Fixed employer-occupation mix | Single-worksite filings only | Without the straddling quarter |
|---|---:|---|---:|---:|---:|
| Colorado | -0.1 | +0.9 (without Infosys Limited, 3.7% of weight) | -0.9 | -1.3 | no straddling quarter |
| New York City | +0.2 | 0.0 (without Capgemini America Inc, 1.2% of weight) | +0.4 | +0.3 | +0.3 |
| California | +5.8 | +1.7 (without Wal-Mart Associates, Inc., 3.8% of weight) | +3.7 | +4.5 | no straddling quarter |
| Washington | -0.1 | +0.1 (without T-Mobile USA, Inc., 1.3% of weight) | +0.4 | +0.2 | no straddling quarter |
| New York State, outside New York City | -0.4 | +1.2 (without The Devereux Foundation, 3.2% of weight) | +1.5 | -2.2 | -0.5 |
| Hawaii | -0.8 | +0.1 (without Wal-Mart Associates, Inc., 0.5% of weight) | -1.6 | +0.7 | no straddling quarter |
| District of Columbia | +1.0 | +0.3 (without McKinsey & Company, Inc. United States, 2.6% of weight) | +1.0 | +1.2 | +0.9 |
| Maryland | +0.7 | +0.2 (without Government Employee Insurance Company (GEICO), 1.8% of weight) | +0.4 | +1.3 | no straddling quarter |
| Illinois | +0.1 | 0.0 (without BDO USA, P.C., 0.1% of weight) | -0.3 | -0.5 | no straddling quarter |
| Minnesota | -0.2 | 0.0 (without Persistent Systems, Inc., 2.3% of weight) | -0.5 | -0.4 | no straddling quarter |
| New Jersey | +0.5 | +0.1 (without LTIMindtree Limited, 2.0% of weight) | +0.5 | +0.4 | +0.6 |
| Vermont | -3.1 | -2.1 (without LTIMindtree Limited, 1.8% of weight) | +1.4 | – | no straddling quarter |

Unmatched counts, for scale: the share of all filings stating a range in the four quarters before each law's first quarter and the four from it, in the law's place and in the comparison states. Nothing is held fixed here, so a change in who files moves these as much as a change in how they file.

| Place | Year before | Year from the law | Comparison states, year before | Comparison states, year from the law | Difference in differences, points |
|---|---:|---:|---:|---:|---:|
| Colorado | 41.0% | 43.7% | 35.3% | 35.8% | +2.2 |
| New York City | 25.3% | 24.4% | 34.3% | 33.9% | -0.5 |
| California | 32.6% | 39.3% | 34.1% | 33.6% | +7.3 |
| Washington | 16.4% | 19.4% | 34.1% | 33.6% | +3.5 |
| New York State, outside New York City | 24.9% | 25.3% | 33.9% | 33.2% | +1.1 |
| Hawaii | 31.5% | 30.4% | 33.6% | 33.2% | -0.7 |
| District of Columbia | 28.3% | 31.2% | 33.4% | 32.1% | +4.2 |
| Maryland | 24.4% | 25.0% | 33.2% | 32.1% | +1.6 |
| Illinois | 34.4% | 31.1% | 33.2% | 32.0% | -2.1 |
| Minnesota | 39.3% | 37.2% | 33.2% | 32.0% | -0.9 |
| New Jersey | 25.9% | 25.2% | 32.1% | 30.8% | +0.6 |
| Vermont | 19.0% | 18.9% | 32.1% | 30.8% | +1.2 |

## 2. Switches at the law

An employer switches when, in a place, at least 15 filings in the four quarters before and after a quarter show a range on under 10% before and over 80% after, and over half in that first quarter. "Away" is the reverse. "Enough filings" means at least 15 in the four quarters before the law and in the four from its first quarter, with at least one in that first quarter. For each switching employer, its filings in all other places in the same four quarters: "only here" means ranges on under 20% of them.

| Place | Employers with enough filings | Range share changed under 10 points | Rose 10 points or more | Switched to ranges | Switched away | Where else |
|---|---:|---:|---:|---:|---:|---|
| Colorado | 45 | 35 | 6 | 1 | 0 | mostly ranges elsewhere too: 1 |
| New York City | 205 | 168 | 20 | 0 | 4 |  |
| California | 500 | 380 | 78 | 20 | 1 | fewer than 15 filings elsewhere: 11, mostly ranges elsewhere too: 6, only here: 3 |
| Washington | 125 | 103 | 13 | 2 | 0 | mostly ranges elsewhere too: 2 |
| New York State, outside New York City | 44 | 36 | 4 | 0 | 0 |  |
| Hawaii | 2 | 1 | 0 | 0 | 0 |  |
| District of Columbia | 15 | 14 | 0 | 0 | 0 |  |
| Maryland | 39 | 33 | 2 | 0 | 0 |  |
| Illinois | 137 | 120 | 8 | 0 | 0 |  |
| Minnesota | 34 | 29 | 3 | 0 | 0 |  |
| New Jersey | 112 | 95 | 7 | 0 | 1 |  |
| Vermont | 2 | 2 | 0 | 0 | 0 |  |

Of the 1,260 employer-place pairs with enough filings at the real laws, 1,016 (80.6%) changed their range share by under ten points, 141 (11.2%) rose by ten or more and 103 (8.2%) fell by ten or more. At the made-up laws, of 12,631 pairs, 85.5% changed by under ten points, 6.5% rose and 8.0% fell.

At the real laws, 23 of 1,260 employer-place pairs switched to ranges (1.8%), 20 of them in California. At the made-up laws, 28 of 12,631 did (0.2%), or 0.51% after weighting the made-up laws to the real laws' mix of quarters. Of the 23 switches at the laws, 6 were by employers with enough filings in a comparison state that quarter to apply the same rule there, and 5 of those switched there too. For the other 17 the filings cannot say. Over all 494 real observations where the same employer also had enough filings in a comparison state that quarter, the switch rate was 1.21% in the law's place and 1.11% in the comparison states; that comparison rests on those 6 switches.

## 3. Switches anywhere

The same rule applied to all of an employer's filings pooled across every place, for every quarter with four quarters on each side; each employer is counted once, at its first sharp switch in either direction. Pooling cannot say whether an employer switched in every state. In brackets: those employers' filings in the four quarters after the switch (to ranges) or before it (away).

| First quarter | Switched to ranges | Switched away | Largest switching to ranges |
|---|---:|---:|---|
| 2020 Q4 | 5 (328) | 16 (1,128) | Equinix, Inc., Asm America Inc., Hinduja Tech Inc., Symbotic LLC |
| 2021 Q1 | 7 (280) | 18 (1,372) | Xavient Digital LLC, Allergan Sales, LLC, Sigma-Aldrich Corporation, Emd Millipore Corporation |
| 2021 Q2 | 7 (358) | 10 (330) | Tiger Analytics, Inc., Private National Mortgage Acceptance Company, LLC, BeiGene USA, Inc., Cougar Tech Inc |
| 2021 Q3 | 10 (376) | 10 (415) | M3Bi LLC, Commvault Systems, Inc., Meghaz Inc., Orasys, LLC |
| 2021 Q4 | 4 (86) | 10 (487) | Petco Animal Supplies Stores, Inc., Wilson Sonsini Goodrich & Rosati, PC, Dick's Sporting Goods, Inc., Clean Harbors Environmental Services, Inc. |
| 2022 Q1 | 13 (481) | 21 (908) | Case Western Reserve University, Oportun, Inc., Siri Software Solutions, LLC, PetSmart LLC (f/k/a PetSmart, Inc.) |
| 2022 Q2 | 8 (467) | 17 (3,844) | NK Technolabs, LLC., GoDaddy.com, LLC, Mesons Technologies LLC, Carvana, LLC |
| 2022 Q3 | 6 (226) | 13 (607) | Molex, LLC, Incontact, Inc, Ibase of Fairfield County, LLC, Navitas Business Consulting, Inc |
| 2022 Q4 | 9 (1,364) | 10 (2,259) | Asml US, LP, Lowe's Companies, Inc., Cloud Revolute Inc, Hermes Microvision, Inc. |
| 2023 Q1 | 26 (5,429) | 20 (689) | Apple Inc., Adobe Inc., Sony Interactive Entertainment LLC, ModernaTX, Inc. |
| 2023 Q2 | 17 (2,076) | 14 (515) | ServiceNow, Inc., Palo Alto Networks, Inc., DoorDash, Inc., Airbnb, Inc. |
| 2023 Q3 | 3 (240) | 11 (3,796) | Pure Storage, Inc., Shipt, Inc., TruMinds Technologies, Inc. |
| 2023 Q4 | 1 (254) | 10 (299) | Humana Inc. |
| 2024 Q1 | 8 (196) | 8 (1,038) | Tek Ninjas Solutions, LLC, Cyberbridge International, Inc. d/b/a Creospan, Inc., Flatiron Health, Inc., Mitchell International Inc. |
| 2024 Q2 | 4 (296) | 8 (379) | Paul, Weiss, Rifkind, Wharton & Garrison, LLP, DPR Construction, A General Partnership, Integration Developer Network LLC, Hillcrest Educational Centers, Inc. |
| 2024 Q3 | 1 (25) | 11 (385) | Smart ERP Solutions, Inc. |
| 2024 Q4 | 2 (170) | 10 (273) | Beth Israel Deaconess Medical Center, Inc., Tenstorrent USA Inc. |
| 2025 Q1 | 10 (355) | 8 (324) | Astera Labs, Inc., AIG PC Global Services, Inc., The Boeing Company, Ampere Computing LLC |
| 2025 Q2 | 9 (430) | 10 (363) | Laboratory Corporation of America Holdings, Credit One Bank, N.A., Moss & Associates, LLC, Raas Infotek LLC |
| 2025 Q3 | 8 (728) | 9 (3,321) | Anthropic, PBC, Mongodb, Inc., Lakshya Technologies Inc, Gap Inc. |

Of 19 pairs of neighboring quarters, the pair with the most filings at employers whose first sharp switch was to ranges starts in 2023 Q1. A pooled switch means under 10% of an employer's filings across all places stated a range in the four quarters before and over 80% in the four after; some of its filings after the switch can still state a single wage. That pair was picked after looking at this table, so it is a description, not a test.

## 4. Employers based in the law's place

An employer is based in a place, for a given quarter, when at least half of its filings in the four quarters before were for worksites there. It is at risk when its filings pooled across all places meet the filing counts of the switch rule and stated a range on under 10% of them in those four quarters. For each law: how many at-risk employers based in its place made the pooled switch to ranges in the law's first quarter and in the next, the highest such share in any other quarter, and their part of the first switches counted in measurement 3 for those two quarters. An employer that changes its filings in every state at once cancels in measurement 1 and is counted here. An employer is counted in every quarter where it meets the rule, which can be two neighboring quarters, so the table also gives the number of distinct employers over the law's first quarter and the next.

| Place | Switched in the law's first quarter | In the next quarter | Distinct employers over the two | Highest share in any other quarter | First switches in those two quarters: based here, of all | Their filings in the following year, of all |
|---|---:|---:|---:|---:|---:|---:|
| Colorado | 0 of 8 | 0 of 6 | 0 | 0.0% | 0 of 14 | 0 of 638 |
| New York City | 0 of 89 | 2 of 94 | 2 | 2.4% | 2 of 35 | 105 of 6,793 |
| California | 15 of 223 | 11 of 210 | 24 | 2.2% | 21 of 43 | 6,626 of 7,505 |
| Washington | 0 of 29 | 1 of 25 | 1 | 3.0% | 0 of 43 | 0 of 7,505 |
| New York State, outside New York City | 0 of 22 | 0 of 24 | 0 | 0.0% | 0 of 9 | 0 of 450 |
| Hawaii | 0 of 2 | 0 of 1 | 0 | 0.0% | 0 of 12 | 0 of 492 |
| District of Columbia | 0 of 5 | 0 of 5 | 0 | 0.0% | 0 of 3 | 0 of 195 |
| Maryland | 0 of 23 | 1 of 29 | 1 | 0.0% | 1 of 12 | 20 of 525 |
| Illinois | 0 of 55 | 0 of 60 | 0 | 3.8% | 0 of 19 | 0 of 785 |
| Minnesota | 0 of 14 | 0 of 15 | 0 | 0.0% | 0 of 19 | 0 of 785 |
| New Jersey | 0 of 47 | – | 0 | 2.1% | 0 of 8 | 0 of 728 |
| Vermont | 0 of 1 | – | 0 | 0.0% | 0 of 8 | 0 of 728 |

California has the most such switches (largest based there: Apple Inc., Adobe Inc., ServiceNow, Inc., Palo Alto Networks, Inc.). Those employers did not switch only at home: of their filings for worksites outside California, 53 of 2,197 (2.4%) stated a range in the year before the switch and 1,474 of 1,646 (89.6%) in the year from it. That figure pools the employers and counts every place outside California, other law places included. One employer at a time, and only in the comparison states, which never had such a law: of the 24 distinct employers that switched over the two quarters, 6 had at least 15 filings for worksites there in the year from their switch. Together those stated a range on 43 of 986 such filings (4.4%) in the year before and 725 of 838 (86.5%) in the year from the switch, and 5 of them on over 80%. This counts the share after the switch, not the full switch rule, in those states. By quarter:

| Quarter | Based in California: switched, of those at risk | Share | All other employers: switched, of those at risk | Share |
|---|---:|---:|---:|---:|
| 2020 Q4 | 1 of 219 | 0.5% | 4 of 1,547 | 0.3% |
| 2021 Q1 | 1 of 235 | 0.4% | 7 of 1,660 | 0.4% |
| 2021 Q2 | 3 of 224 | 1.3% | 5 of 1,713 | 0.3% |
| 2021 Q3 | 3 of 244 | 1.2% | 7 of 1,816 | 0.4% |
| 2021 Q4 | 2 of 236 | 0.8% | 3 of 1,832 | 0.2% |
| 2022 Q1 | 4 of 238 | 1.7% | 11 of 1,848 | 0.6% |
| 2022 Q2 | 1 of 238 | 0.4% | 7 of 1,833 | 0.4% |
| 2022 Q3 | 0 of 223 | 0.0% | 7 of 1,776 | 0.4% |
| 2022 Q4 | 2 of 219 | 0.9% | 8 of 1,777 | 0.5% |
| 2023 Q1 | 15 of 223 | 6.7% | 12 of 1,832 | 0.7% |
| 2023 Q2 | 11 of 210 | 5.2% | 15 of 1,857 | 0.8% |
| 2023 Q3 | 1 of 188 | 0.5% | 2 of 1,821 | 0.1% |
| 2023 Q4 | 0 of 177 | 0.0% | 1 of 1,794 | 0.1% |
| 2024 Q1 | 1 of 194 | 0.5% | 8 of 1,838 | 0.4% |
| 2024 Q2 | 0 of 204 | 0.0% | 7 of 1,942 | 0.4% |
| 2024 Q3 | 0 of 202 | 0.0% | 1 of 1,963 | 0.1% |
| 2024 Q4 | 2 of 188 | 1.1% | 1 of 1,915 | 0.1% |
| 2025 Q1 | 4 of 185 | 2.2% | 7 of 1,902 | 0.4% |
| 2025 Q2 | 1 of 197 | 0.5% | 10 of 1,966 | 0.5% |
| 2025 Q3 | 3 of 182 | 1.6% | 5 of 1,900 | 0.3% |

The split by where an employer is based was made after seeing measurement 3, and the New York City, California and Washington laws began within three months of each other. This describes the filings. It does not show that a law caused the switches.

## The clearest single case

The largest employer that switched only in a law's place: Wal-Mart Associates, Inc., California, law effective 2023-01-01. "Elsewhere" is all other states combined; single states can differ.

| Half year | Filings in California | With a range | Filings elsewhere | With a range |
|---|---:|---:|---:|---:|
| 2019 H2 | 155 | 0% | 215 | 0% |
| 2020 H1 | 599 | 0% | 926 | 0% |
| 2020 H2 | 300 | 0% | 348 | 0% |
| 2021 H1 | 700 | 0% | 1248 | 0% |
| 2021 H2 | 638 | 0% | 887 | 0% |
| 2022 H1 | 766 | 0% | 1245 | 0% |
| 2022 H2 | 463 | 0% | 820 | 2% |
| 2023 H1 | 525 | 88% | 977 | 1% |
| 2023 H2 | 466 | 100% | 839 | 4% |
| 2024 H1 | 770 | 100% | 1494 | 2% |
| 2024 H2 | 554 | 100% | 1412 | 2% |
| 2025 H1 | 932 | 100% | 1574 | 3% |
| 2025 H2 | 415 | 100% | 536 | 6% |
| 2026 H1 | 697 | 100% | 1271 | 1% |

## Limits

1. A Labor Condition Application is not a job posting. The laws govern postings; any change here runs through how employers fill in a federal form.
2. Measurement 1 compares an employer's filings across places. A change an employer makes in every place at once cancels in it. A change in which employers file in a place moves it, and so does a change in where among the comparison states an employer files, since those states are pooled by filing count.
3. Several laws start on January 1, when pay cycles also reset, and California and Washington start on the same day.
4. Employers are grouped by normalized name, which joins some employers and splits others.
5. An application lists worksites, and the study reads the first; remote work covered by a law can be filed under another state.
6. The 2020 to 2021 years include pandemic disruption and rule changes, which overlap the Colorado law.
7. Nothing here estimates what the laws did to pay. That would need payroll or offer data.
