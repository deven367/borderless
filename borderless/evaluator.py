"""Core evaluation engine.

Extracts evidence from profile.yaml and scores it against USCIS criteria.
Nuanced gap analysis and action items are delegated to the LLM review.
"""

from __future__ import annotations

import re
from calendar import monthrange
from dataclasses import dataclass, field
from datetime import date
from math import isfinite
from typing import Any, Sequence

from .criteria import CriterionResult, Strength
from .intl_visas import IntlPathway, evaluate_international
from .profile_loader import completed_education, date_bound, validate_profile

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get(profile: dict, *keys: str, default: Any = None) -> Any:
    """Nested dict lookup."""
    obj = profile
    for k in keys:
        if isinstance(obj, dict):
            obj = obj.get(k, default)
        else:
            return default
    return obj


def _list(val: Any) -> list:
    if val is None:
        return []
    return val if isinstance(val, list) else [val]


def _fmt_item(item: Any, keys: tuple[str, ...] = ("name",), fallback: str = "unnamed") -> str:
    if isinstance(item, dict):
        parts = [str(item.get(k, "")) for k in keys if item.get(k)]
        return " | ".join(parts) if parts else fallback
    return str(item)


# ---------------------------------------------------------------------------
# Shared criterion evaluators (used by EB-1A, EB-1B, and O-1A)
# ---------------------------------------------------------------------------

def _eval_awards(p: dict) -> tuple[Strength, list[str]]:
    awards = _list(_get(p, "awards"))
    hackathons = _list(_get(p, "hackathons"))
    all_items = awards + hackathons

    evidence = [
        f"{label}: {_fmt_item(a, ('name', 'year', 'result'))}"
        for label, items in (("Award", awards), ("Hackathon placement", hackathons))
        for a in items
    ]

    # ponytail: scope-only award signals can inflate placements; use documented recognition/excellence for adjudication.
    broad_scope = [
        a for a in all_items
        if isinstance(a, dict) and a.get("scope") in ("national", "international")
    ]

    if len(broad_scope) >= 2:
        strength = Strength.STRONG
    elif broad_scope or len(all_items) >= 2:
        strength = Strength.MODERATE
    elif all_items:
        strength = Strength.WEAK
    else:
        strength = Strength.NOT_MET

    return strength, evidence


def _eval_membership(p: dict) -> tuple[Strength, list[str]]:
    memberships = _list(_get(p, "memberships"))
    evidence = [
        m.get("name", str(m)) if isinstance(m, dict) else str(m)
        for m in memberships
    ]

    selective = [
        m for m in memberships
        if isinstance(m, dict) and m.get("requires_outstanding_achievement")
    ]

    if selective:
        strength = Strength.STRONG
    elif memberships:
        strength = Strength.WEAK
    else:
        strength = Strength.NOT_MET

    return strength, evidence


def _eval_press(p: dict) -> tuple[Strength, list[str]]:
    press = _list(_get(p, "press"))
    evidence = [
        item.get("title", str(item)) if isinstance(item, dict) else str(item)
        for item in press
    ]

    major = [item for item in press if isinstance(item, dict) and item.get("major")]

    if len(major) >= 2:
        strength = Strength.STRONG
    elif major:
        strength = Strength.MODERATE
    elif press:
        strength = Strength.WEAK
    else:
        strength = Strength.NOT_MET

    return strength, evidence


def _eval_judging(p: dict) -> tuple[Strength, list[str]]:
    reviewing = _list(_get(p, "reviewing"))
    evidence = [
        f"{r.get('venue', '?')} ({r.get('year', '?')}) – {r.get('role', 'reviewer')}"
        if isinstance(r, dict) else str(r)
        for r in reviewing
    ]

    top_venues = [
        r for r in reviewing
        if isinstance(r, dict) and r.get("tier") in ("A*", "A", "top")
    ]

    if len(top_venues) >= 2:
        strength = Strength.STRONG
    elif reviewing:
        strength = Strength.MODERATE
    else:
        strength = Strength.NOT_MET

    return strength, evidence


def _eval_original_contributions(p: dict) -> tuple[Strength, list[str]]:
    publications = _list(_get(p, "publications"))
    oss = _list(_get(p, "open_source_contributions"))
    citations_total = _get(p, "metrics", "total_citations", default=0) or 0
    h_index = _get(p, "metrics", "h_index", default=0) or 0

    evidence = []
    for pub in publications:
        if isinstance(pub, dict):
            cite_str = f", {pub['citations']} cites" if "citations" in pub else ""
            evidence.append(f"{pub.get('title', '?')} @ {pub.get('venue', '?')}{cite_str}")
    for o in oss:
        if isinstance(o, dict):
            evidence.append(f"OSS: {o.get('project', '?')} – {o.get('impact', '')}")
        else:
            evidence.append(f"OSS: {o}")

    if h_index >= 10 or citations_total >= 200:
        strength = Strength.STRONG
    elif h_index >= 5 or citations_total >= 50 or (publications and oss):
        strength = Strength.MODERATE
    elif publications or oss:
        strength = Strength.WEAK
    else:
        strength = Strength.NOT_MET

    return strength, evidence


def _eval_scholarly_articles(p: dict) -> tuple[Strength, list[str]]:
    publications = _list(_get(p, "publications"))
    evidence = []
    peer_reviewed = []
    for pub in publications:
        if isinstance(pub, dict):
            evidence.append(f"{pub.get('title', '?')} @ {pub.get('venue', '?')} ({pub.get('year', '?')})")
            if pub.get("peer_reviewed"):
                peer_reviewed.append(pub)
        else:
            evidence.append(str(pub))

    if len(peer_reviewed) >= 5:
        strength = Strength.STRONG
    elif len(peer_reviewed) >= 2:
        strength = Strength.MODERATE
    elif peer_reviewed or publications:
        strength = Strength.WEAK
    else:
        strength = Strength.NOT_MET

    return strength, evidence


def _eval_leading_role(p: dict) -> tuple[Strength, list[str]]:
    roles = [
        r for r in _list(p.get("leading_roles"))
        if isinstance(r, dict) and r.get("critical_role") is not False
    ]
    work = [
        r for r in _list(p.get("work_experience"))
        if isinstance(r, dict) and r.get("critical_role") is True
    ]
    candidates = roles + work
    evidence = [_fmt_item(r, ("role", "title", "organization")) for r in candidates]
    qualifying = [
        r for items, label in ((roles, "role"), (work, "title")) for r in items
        if r.get("distinguished") is True and r.get(label) and r.get("organization")
    ]
    if len(qualifying) >= 2:
        strength = Strength.STRONG
    elif qualifying:
        strength = Strength.MODERATE
    elif candidates:
        strength = Strength.WEAK
    else:
        strength = Strength.NOT_MET
    return strength, evidence


def _eval_high_salary(p: dict) -> tuple[Strength, list[str]]:
    salary = _get(p, "salary")
    if not salary:
        return Strength.NOT_MET, []
    amount = salary.get("amount")
    if amount is None:
        return Strength.NOT_MET, ["Salary amount not provided"]
    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not isfinite(amount) or amount < 0:
        raise ValueError("salary.amount must be a finite non-negative number")
    evidence = [f"{amount:,} {salary.get('currency', 'USD')}/yr as {salary.get('role', '?')}"]
    percentile = salary.get("percentile")
    comparison = [salary.get(k) for k in ("comparison_source", "comparison_field", "comparison_location")]
    if percentile is None or not all(comparison):
        return Strength.WEAK, evidence
    if isinstance(percentile, bool) or not isinstance(percentile, (int, float)) or not 0 <= percentile <= 100:
        raise ValueError("salary.percentile must be a number from 0 to 100")
    evidence.append(f"Percentile {percentile}: {comparison[1]} in {comparison[2]} (source: {comparison[0]})")
    strength = Strength.STRONG if percentile >= 95 else Strength.MODERATE if percentile >= 90 else Strength.WEAK
    return strength, evidence


# ---------------------------------------------------------------------------
# EB-1A (10 criteria, need >= 3)
# ---------------------------------------------------------------------------

_EB1A_EVALUATORS: list[tuple[str, str, Any]] = [
    ("eb1a_1", "Prizes / Awards", _eval_awards),
    ("eb1a_2", "Membership in Associations", _eval_membership),
    ("eb1a_3", "Published Material About the Person", _eval_press),
    ("eb1a_4", "Judging the Work of Others", _eval_judging),
    ("eb1a_5", "Original Contributions of Major Significance", _eval_original_contributions),
    ("eb1a_6", "Authorship of Scholarly Articles", _eval_scholarly_articles),
    ("eb1a_7", "Artistic Exhibitions", None),
    ("eb1a_8", "Leading or Critical Role", _eval_leading_role),
    ("eb1a_9", "High Salary / Remuneration", _eval_high_salary),
    ("eb1a_10", "Commercial Success in Performing Arts", None),
]


def evaluate_eb1a(profile: dict) -> list[CriterionResult]:
    results = []
    for cid, name, fn in _EB1A_EVALUATORS:
        if fn is None:
            results.append(CriterionResult(cid, name, Strength.NOT_MET))
            continue
        strength, evidence = fn(profile)
        results.append(CriterionResult(cid, name, strength, evidence))
    return results


# ---------------------------------------------------------------------------
# EB-1B (6 criteria, need >= 2, plus prereqs)
# ---------------------------------------------------------------------------

def _completed_advanced_degrees(profile: dict, as_of: date | None = None) -> list[dict]:
    advanced = []
    for edu in completed_education(profile, as_of):
        degree = (edu.get("degree") or "").lower()
        if any(kw in degree for kw in ("master", "doctor", "phd", "m.s.", "m.sc")):
            advanced.append(edu)
    return advanced


def _eval_eb1b_experience(p: dict, as_of: date | None = None) -> tuple[bool, list[str]]:
    """Count non-overlapping, completed qualifying months conservatively."""
    today = as_of or date.today()
    degrees = {e.get("id") for e in _completed_advanced_degrees(p, today) if e.get("id")}
    intervals = []
    details = []
    for work in _list(p.get("work_experience")):
        if not isinstance(work, dict):
            continue
        title = (work.get("title") or "").lower()
        if not (work.get("graduate_experience") is True or any(
            k in title for k in ("research", "professor", "teaching", "instructor", "postdoc")
        )):
            continue
        graduate = work.get("graduate_experience", bool(re.search(r"\b(graduate|postgraduate|doctoral|ph\.?d)\b", title)))
        if graduate and not (
            work.get("education_id") in degrees and work.get("graduate_experience_evidence")
        ):
            details.append(f"{work.get('title')}: graduate experience conditions unestablished")
            continue
        try:
            start = date_bound(work.get("start"), latest=True)
            raw_end = work.get("end", "present")
            end = today if raw_end == "present" else min(today, date_bound(raw_end))
        except (ValueError, TypeError):
            details.append(f"{work.get('title')}: dates unassessed")
            continue
        if start < end:
            intervals.append((start, end))
            details.append(f"{work.get('title')} at {work.get('organization', '?')} ({start}–{end})")
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    # ponytail: whole months undercount fragmented partial months; document exact dates for attorney assessment.
    months = sum(
        (end.year - start.year) * 12 + end.month - start.month
        - (end.day < min(start.day, monthrange(end.year, end.month)[1]))
        for start, end in merged
    )
    details.append(f"{months} completed non-overlapping qualifying months as of {today}")
    return months >= 36, details


def _eval_eb1b_original_research(p: dict) -> tuple[Strength, list[str]]:
    """EB-1B criterion 5: lower bar than EB-1A (no 'major significance')."""
    publications = _list(_get(p, "publications"))
    oss = _list(_get(p, "open_source_contributions"))
    evidence = []
    for pub in publications:
        if isinstance(pub, dict):
            evidence.append(f"{pub.get('title', '?')} @ {pub.get('venue', '?')}")
    for o in oss:
        if isinstance(o, dict):
            evidence.append(f"OSS: {o.get('project', '?')}")

    if publications and (oss or len(publications) >= 2):
        strength = Strength.STRONG
    elif publications:
        strength = Strength.MODERATE
    else:
        strength = Strength.NOT_MET

    return strength, evidence


_EB1B_EVALUATORS: list[tuple[str, str, Any]] = [
    ("eb1b_1", "Major Prizes or Awards", _eval_awards),
    ("eb1b_2", "Membership in Associations", _eval_membership),
    ("eb1b_3", "Published Material About the Person", _eval_press),
    ("eb1b_4", "Judging the Work of Others", _eval_judging),
    ("eb1b_5", "Original Research Contributions", _eval_eb1b_original_research),
    ("eb1b_6", "Authorship of Scholarly Articles", _eval_scholarly_articles),
]


def _eval_eb1b_job(profile: dict) -> CriterionResult:
    offer = profile.get("eb1b_job_offer") or {}
    evidence = [f"{offer.get('position_type', '?')} at {offer.get('employer', '?')}"] if offer else []
    documented = all(offer.get(k) for k in ("employer", "offer_letter"))
    position = offer.get("position_type") in ("tenured", "tenure_track", "permanent_research")
    employer = offer.get("employer_type") in ("university", "higher_education")
    if offer.get("employer_type") == "private_research":
        researchers = offer.get("full_time_researchers", 0)
        employer = (
            isinstance(researchers, int) and not isinstance(researchers, bool)
            and researchers >= 3 and bool(offer.get("research_accomplishments"))
        )
    qualified = documented and position and employer and offer.get("country") == "US"
    if qualified:
        evidence.append(f"Qualifying U.S. offer documented by {offer['offer_letter']}")
    return CriterionResult(
        "eb1b_job", "Qualifying U.S. Job Offer (required)",
        Strength.STRONG if qualified else Strength.WEAK if offer else Strength.NOT_MET,
        evidence,
    )


def evaluate_eb1b(profile: dict) -> list[CriterionResult]:
    exp_met, exp_details = _eval_eb1b_experience(profile)

    results = [
        CriterionResult(
            "eb1b_prereq", "3+ Years Research/Teaching Experience",
            Strength.STRONG if exp_met else Strength.NOT_MET,
            evidence=exp_details,
        ),
    ]

    for cid, name, fn in _EB1B_EVALUATORS:
        strength, evidence = fn(profile)
        results.append(CriterionResult(cid, name, strength, evidence))

    results.append(_eval_eb1b_job(profile))

    return results


# ---------------------------------------------------------------------------
# EB2-NIW (Dhanasar 3-prong test)
# ---------------------------------------------------------------------------

def _eval_niw_prong1(p: dict) -> CriterionResult:
    endeavor = _get(p, "proposed_endeavor")
    field_val = _get(p, "field", default="")

    evidence = []
    if endeavor:
        evidence.append(f"Proposed endeavor: {endeavor}")
    if field_val:
        evidence.append(f"Field: {field_val}")

    ai_keywords = {"ai", "artificial intelligence", "machine learning", "nlp",
                   "natural language processing", "deep learning", "computer science"}
    is_ai = any(kw in (field_val or "").lower() for kw in ai_keywords)

    if endeavor and is_ai:
        strength = Strength.STRONG
    elif endeavor:
        strength = Strength.MODERATE
    else:
        strength = Strength.WEAK
        evidence.append("(inferred from profile)")

    return CriterionResult("niw_1", "Substantial Merit & National Importance", strength, evidence)


def _eval_niw_prong2(p: dict) -> CriterionResult:
    publications = _list(_get(p, "publications"))
    education = _list(_get(p, "education"))
    completed = completed_education(p)
    reviewing = _list(_get(p, "reviewing"))
    oss = _list(_get(p, "open_source_contributions"))

    evidence = []
    for e in education:
        if isinstance(e, dict):
            state = "completed" if e in completed else "completion unestablished"
            evidence.append(f"{e.get('degree', '?')} – {e.get('institution', '?')} ({state}; year {e.get('year', 'unreported')})")
    evidence.append(f"{len(publications)} publications")
    if reviewing:
        evidence.append(f"Reviewer for {len(reviewing)} venues")
    if oss:
        evidence.append(f"{len(oss)} open-source contributions")

    score = 0
    if any(any(k in e.get("degree", "").lower() for k in ("doctor", "phd")) for e in completed):
        score += 2
    score += min(len(publications), 3)
    score += min(len(reviewing), 2)
    score += min(len(oss), 2)

    if score >= 6:
        strength = Strength.STRONG
    elif score >= 3:
        strength = Strength.MODERATE
    else:
        strength = Strength.WEAK

    return CriterionResult("niw_2", "Well-Positioned to Advance Endeavor", strength, evidence)


def _eval_niw_prong3(p: dict) -> CriterionResult:
    waiver = p.get("niw_waiver") or {}
    argument = waiver.get("argument")
    documents = waiver.get("evidence") or []
    evidence = ([f"Waiver-benefit argument: {argument}"] if argument else []) + list(documents)
    strength = Strength.MODERATE if argument and documents else Strength.WEAK
    return CriterionResult("niw_3", "Benefit to Waive Job Offer", strength, evidence)


def evaluate_niw(profile: dict) -> list[CriterionResult]:
    return [
        _eval_niw_prong1(profile),
        _eval_niw_prong2(profile),
        _eval_niw_prong3(profile),
    ]


def evaluate_eb2_base(profile: dict) -> CriterionResult:
    advanced = _completed_advanced_degrees(profile)
    evidence = [f"{e.get('degree', '?')} – {e.get('institution', '?')}" for e in advanced]
    if advanced:
        return CriterionResult("eb2_base", "EB-2 Base Qualification", Strength.STRONG, evidence)
    return CriterionResult(
        "eb2_base", "EB-2 Base Qualification", Strength.WEAK,
        ["Advanced degree not established; bachelor's plus five years of progressive "
         "post-degree experience or exceptional ability requires separate assessment."],
    )


# ---------------------------------------------------------------------------
# O-1A (reuses the eight applicable evidence categories)
# ---------------------------------------------------------------------------

def evaluate_o1a(eb1a_results: list[CriterionResult]) -> CriterionResult:
    """Assess only initial evidence signals, not sustained acclaim or totality."""
    applicable = {"eb1a_1", "eb1a_2", "eb1a_3", "eb1a_4", "eb1a_5", "eb1a_6", "eb1a_8", "eb1a_9"}
    met = len({
        r.criterion_id for r in eb1a_results
        if r.criterion_id in applicable and r.strength in (Strength.MODERATE, Strength.STRONG)
    })
    evidence = [
        f"Applicable O-1A criteria with moderate+ signals: {met}/8 (threshold: 3)",
        "Sustained acclaim and very-top-of-field totality assessment remain unassessed; a qualifying petition is required.",
    ]
    return CriterionResult(
        "o1a", "O-1A Initial Evidence Threshold",
        Strength.MODERATE if met >= 3 else Strength.WEAK, evidence,
    )


# ---------------------------------------------------------------------------
# Aggregate report
# ---------------------------------------------------------------------------

@dataclass
class EvaluationReport:
    name: str
    nationality: str
    country_of_birth: str | None = None
    eb1a_results: list[CriterionResult] = field(default_factory=list)
    eb1b_results: list[CriterionResult] = field(default_factory=list)
    niw_results: list[CriterionResult] = field(default_factory=list)
    eb2_base: CriterionResult | None = None
    o1a_result: CriterionResult | None = None
    intl_results: list[IntlPathway] = field(default_factory=list)

    @property
    def eb1a_met_count(self) -> int:
        return sum(1 for r in self.eb1a_results if r.strength in (Strength.MODERATE, Strength.STRONG))

    @property
    def eb1a_strong_count(self) -> int:
        return sum(1 for r in self.eb1a_results if r.strength == Strength.STRONG)

    @property
    def eb1a_threshold_met(self) -> bool:
        return self.eb1a_met_count >= 3

    @property
    def eb1b_met_count(self) -> int:
        criteria = [r for r in self.eb1b_results if r.criterion_id not in ("eb1b_prereq", "eb1b_job")]
        return sum(1 for r in criteria if r.strength in (Strength.MODERATE, Strength.STRONG))

    @property
    def eb1b_prerequisites_met(self) -> bool:
        prereq = next((r for r in self.eb1b_results if r.criterion_id == "eb1b_prereq"), None)
        job = next((r for r in self.eb1b_results if r.criterion_id == "eb1b_job"), None)
        return (
            bool(prereq and prereq.strength in (Strength.MODERATE, Strength.STRONG))
            and self.eb1b_met_count >= 2
            and bool(job and job.strength in (Strength.MODERATE, Strength.STRONG))
        )

    @property
    def niw_prongs_met(self) -> bool:
        return (
            {r.criterion_id for r in self.niw_results} == {"niw_1", "niw_2", "niw_3"}
            and all(r.strength in (Strength.MODERATE, Strength.STRONG) for r in self.niw_results)
        )

    @property
    def niw_signals_supported(self) -> bool:
        return bool(
            self.eb2_base and self.eb2_base.strength == Strength.STRONG
            and self.niw_prongs_met
        )


def evaluate(profile: dict, country: str | Sequence[str] | None = None) -> EvaluationReport:
    validate_profile(profile)
    eb1a = evaluate_eb1a(profile)
    met = sum(1 for r in eb1a if r.strength in (Strength.MODERATE, Strength.STRONG))
    strong = sum(1 for r in eb1a if r.strength == Strength.STRONG)
    if country is None:
        intl_results = evaluate_international(profile, us_met=met, us_strong=strong)
    elif isinstance(country, str):
        intl_results = [] if country == "us" else evaluate_international(
            profile, us_met=met, us_strong=strong, country=country,
        )
    else:
        selected = list(dict.fromkeys(country))
        if not selected:
            intl_results = evaluate_international(profile, us_met=met, us_strong=strong)
        else:
            intl_codes = [c for c in selected if c != "us"]
            intl_results = (
                evaluate_international(profile, us_met=met, us_strong=strong, country=intl_codes)
                if intl_codes else []
            )
    return EvaluationReport(
        name=profile.get("name", "Unknown"),
        nationality=profile.get("nationality", "Unknown"),
        country_of_birth=profile.get("country_of_birth"),
        eb1a_results=eb1a,
        eb1b_results=evaluate_eb1b(profile),
        niw_results=evaluate_niw(profile),
        eb2_base=evaluate_eb2_base(profile),
        o1a_result=evaluate_o1a(eb1a),
        intl_results=intl_results,
    )
