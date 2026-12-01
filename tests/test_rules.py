"""Known-answer tests for the rules every site number passes through."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline.rules import annualize, employer_key, fein_key, parse_title, step_pct  # noqa: E402


def test_annualize_units():
    assert annualize(100_000, "Year") == 100_000
    assert annualize(50, "Hour") == 104_000          # 50 x 2080
    assert annualize(2_000, "Week") == 104_000
    assert annualize(4_000, "Bi-Weekly") == 104_000
    assert annualize(10_000, "Month") == 120_000


def test_annualize_rejects_implausible_and_unknown():
    assert annualize(5, "Year") is None               # hourly rate typed as yearly
    assert annualize(150_000, "Hour") is None         # yearly rate typed as hourly
    assert annualize(100_000, "Fortnight") is None


def test_employer_key_merges_punctuation_and_suffixes():
    assert employer_key("Meta Platforms, Inc.") == employer_key("META PLATFORMS, INC") == "META PLATFORMS"
    assert employer_key("Google LLC") == "GOOGLE"
    assert employer_key("Amazon.com Services LLC") == "AMAZONCOM SERVICES"
    assert employer_key("Amazon Web Services, Inc.") != employer_key("Amazon.com Services LLC")


def test_fein_key_reads_text_and_numeric_cells_alike():
    assert fein_key("12-3456789") == fein_key(123456789.0) == fein_key(123456789) == "123456789"
    assert fein_key("") == fein_key(None) == fein_key("12-34567") == ""


def test_parse_title_levels():
    t = parse_title("Senior Software Engineer")
    assert (t.family, t.prefix, t.grade) == ("software engineer", "senior", None)
    t = parse_title("Sr. Software Engineer")
    assert (t.family, t.prefix) == ("software engineer", "senior")
    t = parse_title("Software Dev Engineer II")
    assert (t.family, t.prefix, t.grade) == ("software development engineer", None, 2)
    t = parse_title("Software Development Engineer III")
    assert (t.family, t.grade) == ("software development engineer", 3)
    t = parse_title("Senior Staff Software Engineer")
    assert (t.family, t.prefix) == ("software engineer", "senior staff")
    t = parse_title("Technology Consultant 2")
    assert (t.family, t.grade) == ("technology consultant", 2)


def test_parse_title_strips_team_and_codes():
    assert parse_title("Product Manager III - Technical").family == "product manager"
    assert parse_title("Software Engineer (Machine Learning)").family == "software engineer"
    assert parse_title("Manager JC50 - Computer Systems Engineers/Architects").family == "manager"


def test_parse_title_slash_dash_and_suffix_levels():
    assert parse_title("AI/ML Engineer").label == "AI ML Engineer"
    t = parse_title("Programmer/ Developer 2")
    assert (t.family, t.grade) == ("programmer developer", 2)
    t = parse_title("Software Engineer - II")
    assert (t.family, t.grade) == ("software engineer", 2)
    t = parse_title("Analyst - Senior")
    assert (t.family, t.prefix) == ("analyst", "senior")
    t = parse_title("Software Engineer Senior")
    assert (t.family, t.prefix) == ("software engineer", "senior")
    assert parse_title("Software Engineer - Manager").family == "software engineer"


def test_parse_title_keeps_the_job_when_a_unit_comes_first():
    assert parse_title("TikTok Shop - Category Manager - Fashion").family == "tiktok shop category manager"
    assert parse_title("Project - Electrical Engineer").family == "project electrical engineer"
    t = parse_title("Principal - AI Engineer")
    assert (t.family, t.prefix) == ("ai engineer", "principal")
    t = parse_title("Software Development Engineering - Advisor I")
    assert (t.family, t.grade) == ("software development engineering advisor", 1)
    t = parse_title("Project - Lead Software Engineer II")
    assert (t.family, t.prefix, t.grade) == ("project software engineer", "lead", 2)
    # A head that already names a job still drops the team after the dash.
    assert parse_title("Product Manager - Payments").family == "product manager"


def test_parse_title_of_staff_is_a_job_not_a_level():
    assert parse_title("Chief of Staff").label == "Chief Of Staff"
    t = parse_title("Senior Member of Technical Staff")
    assert (t.family, t.prefix) == ("member of technical staff", "senior")
    t = parse_title("Software Engineer Staff")
    assert (t.family, t.prefix) == ("software engineer", "staff")


def test_parse_title_comma_forms():
    t = parse_title("Manager III, Software Dev")
    assert (t.family, t.grade) == ("manager software development", 3)
    assert parse_title("Software Engineer, Machine Learning").family == "software engineer machine learning"


def test_parse_title_keeps_bare_words():
    # "Associate" and "Staff" alone are jobs, not modifiers of nothing.
    assert parse_title("Associate").family == "associate"
    assert parse_title("Associate").prefix is None
    assert parse_title("") is None


def test_rank_order():
    order = ["Junior Software Engineer", "Software Engineer", "Software Engineer II",
             "Senior Software Engineer", "Staff Software Engineer", "Principal Software Engineer"]
    ranks = [parse_title(t).rank for t in order]
    assert ranks == sorted(ranks)


def test_step_pct():
    assert step_pct(200_000, 236_000) == 18.0
    assert step_pct(100_000, 100_000) == 0.0
    assert step_pct(100_000, 90_000) == -10.0


def test_grid_comparison_and_interval():
    from pipeline.build import grid_comparison, median_interval
    rows = lambda wage, floor, n=5: [{"wage": wage, "prevailing": floor, "at_prevailing": wage == floor} for _ in range(n)]
    ladders = {"A": [{"rungs": [{"rows": rows(100, 100)}, {"rows": rows(120, 110), "step_pct": 20.0}, {"rows": rows(150, None), "step_pct": 25.0}]}]}
    # One step can be compared (the top rung has no prevailing wage); half its filings sit at the floor.
    assert grid_comparison(ladders) == [{"employer": "A", "wage_step": 20.0, "floor_step": 10.0, "at_floor": 0.5}]
    steps = [("A", 10.0), ("A", 12.0), ("B", 20.0), ("C", 30.0)]
    lo, hi = median_interval(steps, reps=200)
    assert 10.0 <= lo <= hi <= 30.0 and median_interval(steps, reps=200) == [lo, hi]   # seeded, so repeatable


def test_level_order_check_counts_each_step_once():
    from pipeline.build import level_order_check
    rung = lambda levels, at_floor=False: {"rows": [{"pw_level": lv, "wage": 100, "prevailing": 100 if at_floor else 90} for lv in levels]}
    ladders = {"A": [{"rungs": [rung(["I"] * 5), rung(["II"] * 5), rung(["II"] * 5), rung(["I"] * 5), rung(["III"] * 4)]}]}
    assert level_order_check(ladders) == {"agree": 1, "tie": 1, "disagree": 1, "untested": 1, "agree_share": 33.3}
    # Restricting the filings can leave a rung with too few wage levels to test.
    floor = {"B": [{"rungs": [rung(["I"] * 5, at_floor=True), rung(["II"] * 5)]}]}
    assert level_order_check(floor, lambda f: f["wage"] > f["prevailing"])["untested"] == 1
