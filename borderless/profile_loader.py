"""Load and validate a candidate profile from YAML."""

from __future__ import annotations

import warnings
from calendar import monthrange
from datetime import date
from math import isfinite
from pathlib import Path
from typing import Any

import yaml

_SCALARS = dict.fromkeys(
    ("name", "resume", "github", "linkedin", "website", "google-scholar",
     "nationality", "country_of_birth", "field", "proposed_endeavor"), str
)
_LISTS = {
    "education": {"id": str, "degree": str, "institution": str, "year": int, "status": str},
    "publications": {"title": str, "venue": str, "year": int, "citations": int,
                     "peer_reviewed": bool, "first_author": bool},
    "reviewing": {"venue": str, "year": int, "role": str, "tier": str},
    "hackathons": {"name": str, "year": int, "result": str, "scope": str},
    "awards": {"name": str, "year": int, "scope": str},
    "memberships": {"name": str, "requires_outstanding_achievement": bool},
    "press": {"title": str, "major": bool},
    "leading_roles": {"role": str, "organization": str, "distinguished": bool, "critical_role": bool},
    "work_experience": {"title": str, "organization": str, "start": "date", "end": "date",
                        "description": str, "critical_role": bool, "distinguished": bool,
                        "graduate_experience": bool, "education_id": str, "graduate_experience_evidence": list},
    "open_source_contributions": {"project": str, "impact": str, "role": str},
}
_MAPPINGS = {
    "metrics": {"total_citations": int, "h_index": int, "paper_count": int, "source": str},
    "timeline": {"phd_expected": int, "opt_end_estimate": int, "current_year": int, "status": str},
    "salary": {"amount": (float, type(None)), "currency": str, "role": str, "percentile": float,
               "comparison_source": str, "comparison_field": str, "comparison_location": str},
    "eb1b_job_offer": {"employer": str, "country": str, "position_type": str, "employer_type": str,
                       "offer_letter": str, "full_time_researchers": int, "research_accomplishments": list},
    "niw_waiver": {"argument": str, "evidence": list},
}


def _check_fields(data: dict, fields: dict, prefix: str = "") -> None:
    for field, kind in fields.items():
        if field not in data:
            continue
        value, path = data[field], f"{prefix}{field}"
        if isinstance(kind, tuple):
            if value is None:
                continue
            kind = kind[0]
        if kind == "date":
            if value == "present" and field == "end":
                continue
            try:
                date_bound(value)
            except (ValueError, TypeError) as exc:
                raise ValueError(f"{path}: expected YYYY, YYYY-MM, or YYYY-MM-DD") from exc
            continue
        if kind is float:
            try:
                valid = type(value) in (int, float) and isfinite(value) and value >= 0
            except OverflowError:
                valid = False
        elif kind is int:
            valid = type(value) is int and value >= 0
        elif kind is list:
            valid = isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value)
        else:
            valid = isinstance(value, kind) and (kind is not str or bool(value.strip()))
        if not valid:
            raise ValueError(f"{path}: expected {kind.__name__}" + (" (finite, non-negative, not boolean)" if kind in (int, float) else ""))
        if field in ("year", "phd_expected", "opt_end_estimate") and not 1 <= value <= 9999:
            raise ValueError(f"{path}: year must be between 1 and 9999")


def validate_profile(data: Any) -> dict[str, Any]:
    """Validate provided fields; absent optional evidence remains unassessed."""
    if not isinstance(data, dict):
        raise ValueError("profile: expected a YAML mapping")
    unknown = set(data) - _SCALARS.keys() - _LISTS.keys() - _MAPPINGS.keys()
    if unknown:
        warnings.warn(f"Unknown profile keys: {', '.join(sorted(map(str, unknown)))}", UserWarning)
    _check_fields(data, _SCALARS)
    for section, fields in _MAPPINGS.items():
        if section in data:
            if not isinstance(data[section], dict):
                raise ValueError(f"{section}: expected a mapping")
            _check_fields(data[section], fields, f"{section}.")
    for section, fields in _LISTS.items():
        if section not in data:
            continue
        if not isinstance(data[section], list):
            raise ValueError(f"{section}: expected a list of mappings")
        for i, item in enumerate(data[section]):
            path = f"{section}[{i}]"
            if not isinstance(item, dict):
                raise ValueError(f"{path}: expected a mapping")
            _check_fields(item, fields, f"{path}.")
    education = data.get("education") or []
    ids = [e["id"] for e in education if "id" in e]
    if len(set(ids)) != len(ids):
        raise ValueError("education.id: degree IDs must be unique")
    for i, edu in enumerate(education):
        if "status" in edu and edu["status"] not in ("completed", "expected", "in_progress"):
            raise ValueError(f"education[{i}].status: expected completed, expected, or in_progress")
    for i, work in enumerate(data.get("work_experience") or []):
        if "education_id" in work and work["education_id"] not in ids:
            raise ValueError(f"work_experience[{i}].education_id: no matching education.id")
        if "start" in work and "end" in work and work["end"] != "present":
            if date_bound(work["start"]) > date_bound(work["end"], latest=True):
                raise ValueError(f"work_experience[{i}].end: precedes start")
    if (data.get("salary") or {}).get("percentile", 0) > 100:
        raise ValueError("salary.percentile: expected 0 to 100")
    metrics, pubs = data.get("metrics") or {}, data.get("publications") or []
    differences = []
    if "paper_count" in metrics and metrics["paper_count"] != len(pubs):
        differences.append(f"metrics.paper_count={metrics['paper_count']} vs {len(pubs)} listed entries")
    if pubs and "total_citations" in metrics and all("citations" in p for p in pubs):
        total = sum(p["citations"] for p in pubs)
        if metrics["total_citations"] != total:
            differences.append(f"metrics.total_citations={metrics['total_citations']} vs listed total {total}")
    h = metrics.get("h_index", 0)
    if ("paper_count" in metrics and h > metrics["paper_count"]) or ("total_citations" in metrics and h * h > metrics["total_citations"]):
        differences.append("metrics.h_index is inconsistent with the supplied aggregate counts")
    if differences:
        warnings.warn("; ".join(differences) + "; verify source coverage/date; supplied metrics were not overwritten", UserWarning)
    return data



def load_profile(path: str | Path) -> dict[str, Any]:
    """Read *profile.yaml* and return a plain dict."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Profile not found: {path}")
    try:
        with open(path, encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
    except yaml.YAMLError as exc:
        raise ValueError(f"{path}: invalid YAML: {exc}") from exc
    return validate_profile(data)


def completed_education(profile: dict, as_of: date | None = None) -> list[dict]:
    """Past graduation implies completion unless explicitly expected/in progress."""
    today = as_of or date.today()
    completed = []
    for edu in profile.get("education") or []:
        if not isinstance(edu, dict) or edu.get("status") in ("expected", "in_progress"):
            continue
        year = edu.get("year")
        if year is not None and (not isinstance(year, int) or isinstance(year, bool) or year > today.year):
            continue
        if edu.get("status") == "completed" or (year is not None and year < today.year):
            completed.append(edu)
    return completed


def date_bound(value: Any, *, latest: bool = False) -> date:
    """Parse supported dates; choose conservative bounds for coarse dates."""
    if type(value) is date:
        return value
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError("expected YYYY, YYYY-MM, or YYYY-MM-DD")
    text = str(value)
    if len(text) == 4 and text.isdigit():
        return date(int(text), 12, 31) if latest else date(int(text), 1, 1)
    if len(text) == 7:
        first = date.fromisoformat(text + "-01")
        return first.replace(day=monthrange(first.year, first.month)[1]) if latest else first
    if len(text) != 10 or text[4] != "-" or text[7] != "-":
        raise ValueError("expected YYYY, YYYY-MM, or YYYY-MM-DD")
    return date.fromisoformat(text)
