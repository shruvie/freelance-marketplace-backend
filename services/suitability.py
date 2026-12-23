"""Rule-based freelancer suitability checker.

Mirrors web/src/lib/suitability.js so both servers apply the same rules:
  1. Mandatory skills: every skill the client marked as mandatory must be
     listed in the freelancer's profile skills.
     Projects with no mandatory list (posted before the feature) treat all
     listed skills as mandatory.
  2. Experience: the freelancer's years of experience must meet the
     project's required level. Years come from the profile's work history
     when there is one, else from the typed experience_years.
If every rule passes the freelancer is eligible; otherwise the missing
requirements are returned. The client still makes the final hiring decision.
"""
import re
from datetime import date
from typing import Iterable, Optional

LEVEL_MIN_YEARS = {"beginner": 0, "intermediate": 2, "expert": 5}


def min_years_for_level(level: Optional[str]) -> int:
    return LEVEL_MIN_YEARS.get(str(level or "").strip().lower(), 0)


def normalize_skill(skill) -> str:
    """"Node.js", "node js" and "NodeJS" all compare equal."""
    return re.sub(r"[\s._-]+", "", str(skill or "").lower())


def _clean(values: Optional[Iterable]) -> list:
    return [str(v).strip() for v in (values or []) if v and str(v).strip()]


def _month_index(value) -> Optional[int]:
    m = re.match(r"^(\d{4})-(\d{1,2})", str(value or ""))
    return int(m.group(1)) * 12 + int(m.group(2)) - 1 if m else None


def years_from_work_history(entries, today: Optional[date] = None) -> Optional[float]:
    """Total years covered by work history entries, overlapping jobs counted once."""
    if not isinstance(entries, list):
        return None
    today = today or date.today()
    now_idx = today.year * 12 + today.month - 1
    ranges = []
    for e in entries:
        if not isinstance(e, dict):
            continue
        start = _month_index(e.get("start"))
        if start is None:
            continue
        end = now_idx if e.get("current") or not e.get("end") else _month_index(e.get("end"))
        if end is None or end < start:
            continue
        ranges.append((start, min(end, now_idx) + 1))
    if not ranges:
        return None
    ranges.sort()
    months = 0
    cur_s, cur_e = ranges[0]
    for s, e in ranges[1:]:
        if s <= cur_e:
            cur_e = max(cur_e, e)
        else:
            months += cur_e - cur_s
            cur_s, cur_e = s, e
    months += cur_e - cur_s
    return round(months / 12, 1)


def check_suitability(
    mandatory_skills: Optional[Iterable] = None,
    experience_level: Optional[str] = None,
    freelancer_skills: Optional[Iterable] = None,
    experience_years: Optional[int] = None,
    project_skills: Optional[Iterable] = None,
    work_experience=None,
) -> dict:
    have = {normalize_skill(s) for s in _clean(freelancer_skills)}
    required = _clean(project_skills) if mandatory_skills is None else _clean(mandatory_skills)
    missing_skills = [s for s in required if normalize_skill(s) not in have]

    required_years = min_years_for_level(experience_level)
    history_years = years_from_work_history(work_experience)
    years = history_years
    if years is None and experience_years not in (None, ""):
        try:
            years = float(experience_years)
        except (TypeError, ValueError):
            years = None
    experience_met = required_years == 0 or (years is not None and years >= required_years)

    missing = [f"Mandatory skill: {s}" for s in missing_skills]
    if not experience_met:
        if years is None:
            suffix = " (no work history on your profile)"
        elif history_years is not None:
            suffix = f" (your work history: {years:g} year{'' if years == 1 else 's'})"
        else:
            suffix = f" (your profile: {years:g})"
        missing.append(f"{experience_level} level needs {required_years}+ years of experience{suffix}")

    return {
        "eligible": not missing,
        "missingSkills": missing_skills,
        "experience": {
            "required": experience_level or None,
            "requiredYears": required_years,
            "years": years,
            "met": experience_met,
        },
        "missing": missing,
    }
