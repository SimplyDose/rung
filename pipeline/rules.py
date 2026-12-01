"""Pure rules: wage annualization, employer keys, job-title levels.

Every number on the site passes through these functions. They have no I/O so
they can be tested against known answers (tests/test_rules.py).
"""
from __future__ import annotations

import re
from typing import NamedTuple, Optional

# Full-time year used to annualize: 40 hours x 52 weeks.
PERIODS_PER_YEAR = {"Year": 1, "Month": 12, "Bi-Weekly": 26, "Week": 52, "Hour": 2080}

# Annual base wages outside this band are treated as data-entry errors and dropped.
MIN_ANNUAL, MAX_ANNUAL = 20_000, 2_000_000


def annualize(amount: float, unit: str) -> Optional[float]:
    """Annual base wage in dollars, or None if the unit is unknown or the value is implausible."""
    per = PERIODS_PER_YEAR.get(unit)
    if per is None or amount is None:
        return None
    annual = float(amount) * per
    return annual if MIN_ANNUAL <= annual <= MAX_ANNUAL else None


_SUFFIXES = {
    "INC", "INCORPORATED", "LLC", "LLP", "LP", "LTD", "LIMITED", "CORP", "CORPORATION",
    "CO", "COMPANY", "PLC", "NA", "PC", "PLLC", "USA", "US",
}


def employer_key(name: str) -> str:
    """Stable grouping key for an employer name: uppercase, no punctuation, no legal suffixes.

    "Meta Platforms, Inc." and "META PLATFORMS, INC" both become "META PLATFORMS".
    Different legal entities of one group (Amazon.com Services, Amazon Web Services) stay separate.
    """
    s = re.sub(r"[^A-Z0-9& ]+", " ", name.upper().replace(".COM", "COM"))
    words = s.split()
    while len(words) > 1 and words[-1] in _SUFFIXES:
        words.pop()
    return " ".join(words)


def fein_key(value) -> str:
    """Nine-digit employer ID as text, or "" if the cell does not hold one.

    Spreadsheet readers return a numeric cell as a float (123456789.0); the trailing
    ".0" must not be read as a tenth digit.
    """
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    digits = re.sub(r"\D", "", str(value if value is not None else ""))
    return digits if len(digits) == 9 else ""


# Seniority words that can lead a title, in ascending order. None = no modifier.
_PREFIX_RANK = {
    "junior": 10, "associate": 20, None: 30, "senior": 40, "lead": 50, "staff": 60,
    "senior staff": 70, "principal": 80, "senior principal": 90, "distinguished": 100,
}
_PREFIX_ALIASES = {"sr": "senior", "sr.": "senior", "jr": "junior", "jr.": "junior", "snr": "senior"}
_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6}
_ABBREV = {
    "dev": "development", "eng": "engineer", "engr": "engineer", "mgr": "manager",
    "sw": "software", "swe": "software engineer", "sde": "software development engineer",
    "intel": "intelligence",
}


_ACRONYMS = {"ai", "ml", "qa", "it", "ui", "ux", "hr", "sap", "sql", "erp", "crm", "bi", "etl", "api", "aws",
             "cad", "plc", "rf", "asic", "fpga", "vlsi", "soc", "sre", "nlp", "cpa", "gis", "hvac", "rn", "md"}
_LEVEL_WORDS = {"junior", "associate", "senior", "lead", "staff", "principal", "distinguished"}
# Words that name a job. Used only to decide which side of " - " holds the job ("TikTok Shop - Category Manager").
_JOB_NOUNS = {
    "accountant", "actuary", "administrator", "advisor", "adviser", "analyst", "architect", "attorney", "auditor", "buyer",
    "consultant", "coordinator", "counsel", "designer", "developer", "director", "economist", "editor", "engineer",
    "executive", "fellow", "instructor", "lecturer", "manager", "member", "nurse", "officer", "operator", "pharmacist",
    "physician", "planner", "president", "producer", "professor", "programmer", "recruiter", "representative", "researcher",
    "resident", "scientist", "specialist", "statistician", "strategist", "supervisor", "teacher", "technician", "tester",
    "therapist", "trader", "underwriter", "writer",
}
# "Chief of Staff" and "Member of Technical Staff" end in a level word that is not a level.
_STAFF_NOUN_BEFORE = {"of", "the", "technical", "house"}


def _names_a_job(text: str) -> bool:
    words = [_PREFIX_ALIASES.get(w, w).rstrip(".") for w in re.sub(r"[^a-z0-9. ]+", " ", text).split()]
    words = [x for w in words for x in _ABBREV.get(w, w).split()]
    return any(w in _JOB_NOUNS or w.rstrip("s") in _JOB_NOUNS for w in words)


def _pretty(words: str) -> str:
    return " ".join(w.upper() if w in _ACRONYMS else w.capitalize() for w in words.split())


class Title(NamedTuple):
    family: str            # the job without its level, e.g. "software engineer"
    prefix: Optional[str]  # seniority word, e.g. "senior"
    grade: Optional[int]   # level number, e.g. 2 for "II"

    @property
    def label(self) -> str:
        parts = [_pretty(self.prefix)] if self.prefix else []
        parts.append(_pretty(self.family))
        if self.grade:
            parts.append(str(self.grade))
        return " ".join(parts)

    @property
    def level_label(self) -> str:
        bits = ([_pretty(self.prefix)] if self.prefix else []) + ([f"Level {self.grade}"] if self.grade else [])
        return " ".join(bits) or "Base"

    @property
    def rank(self) -> tuple:
        return (_PREFIX_RANK[self.prefix], self.grade or 0)


def parse_title(raw: str) -> Optional[Title]:
    """Split a job title into family + level. Returns None for empty or unusable titles.

    Rules, in order:
      1. Lowercase. Text in parentheses is dropped. "/" becomes a space ("AI/ML Engineer").
      2. Text after " - " is dropped (team names), unless it is itself a level
         ("Software Engineer - II", "Analyst - Senior"), which is kept, or unless the text before
         the dash names no job and the text after it does ("TikTok Shop - Category Manager"),
         in which case the two are joined so the unit stays in the family.
      3. "Manager III, Software Dev": a numeral before a comma is the grade; the rest joins the family.
      4. Abbreviations are expanded (sr -> senior, dev -> development) and job codes (JC50) removed.
      5. A trailing roman or arabic numeral 1-6 is the grade.
      6. A seniority word (senior, staff, principal, ...) at the start or the end is the prefix.
    Manager and director titles are left as their own families: moving from engineer to
    manager is a job change, not a rung on the same ladder.
    """
    s = raw.lower().strip()
    s = re.sub(r"\(.*?\)", " ", s).replace("/", " ")
    head, *tail = re.split(r"\s[-–—]\s", s)
    s = head
    for n, part in enumerate(tail):
        tokens = [_PREFIX_ALIASES.get(w, w).rstrip(".") for w in part.split()]
        if tokens and all(t in _ROMAN or t in _LEVEL_WORDS or (t.isdigit() and 1 <= int(t) <= 6) for t in tokens):
            s += " " + " ".join(tokens)
        elif n == 0 and not _names_a_job(head) and _names_a_job(part):
            # "Project - Lead Software Engineer II": the seniority word leads the joined title so it is read as a level.
            lead = 0
            while lead < len(tokens) - 1 and tokens[lead] in _LEVEL_WORDS:
                lead += 1
            s = " ".join(tokens[:lead] + [s] + tokens[lead:])
    m = re.match(r"^(.*?)\s+(i{1,3}|iv|v|vi|[1-6])\s*,\s*(.+)$", s)
    comma_grade = None
    if m:
        comma_grade = _ROMAN.get(m.group(2)) or int(m.group(2))
        s = f"{m.group(1)} {m.group(3)}"
    s = re.sub(r"[^a-z0-9.& ]+", " ", s)
    words = [_PREFIX_ALIASES.get(w, w).rstrip(".") for w in s.split()]
    words = [x for w in words for x in _ABBREV.get(w, w).split() if not re.fullmatch(r"jc\d+", x)]
    if not words:
        return None

    grade = comma_grade
    last = words[-1]
    if grade is not None:
        pass
    elif last in _ROMAN and len(words) > 1:
        grade, words = _ROMAN[last], words[:-1]
    elif last.isdigit() and 1 <= int(last) <= 6 and len(words) > 1:
        grade, words = int(last), words[:-1]

    prefix = None
    for cand in ("senior principal", "senior staff"):
        if " ".join(words[:2]) == cand and len(words) > 2:
            prefix, words = cand, words[2:]
            break
    else:
        if words[0] in _LEVEL_WORDS and len(words) > 1:
            prefix, words = words[0], words[1:]
        elif words[-1] in _LEVEL_WORDS and len(words) > 1 and not (words[-1] == "staff" and words[-2] in _STAFF_NOUN_BEFORE):
            prefix, words = words[-1], words[:-1]

    family = " ".join(words)
    if len(family) < 3 or family.isdigit():
        return None
    return Title(family, prefix, grade)


def step_pct(lower_median: float, upper_median: float) -> float:
    """Percentage pay step from one rung to the next, one decimal place."""
    return round((upper_median / lower_median - 1) * 100, 1)
