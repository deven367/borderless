"""Machine-readable schema, validation helpers, and JSON serialization for agents."""

from __future__ import annotations

import warnings
from pathlib import Path
from typing import Any, Sequence

from .criteria import CriterionResult, Strength
from .evaluator import EvaluationReport
from .intl_visas import COUNTRY_ALIASES, COUNTRY_NAMES, IntlPathway, _PATHWAYS
from .policy import POLICY_AS_OF, visa_availability
from .profile_loader import load_profile, validate_profile

SCHEMA_VERSION = "1"

DISCLAIMER = (
    "Directional evidence signals only — not filing readiness, legal eligibility, "
    "or approval predictions. Final merits, international recognition, petition "
    "requirements, and country-specific rules require separate legal review."
)

US_PATHWAYS: tuple[dict[str, Any], ...] = (
    {
        "code": "us",
        "country": "United States",
        "id": "eb1a",
        "pathway": "EB-1A Extraordinary Ability",
        "initial_grant": "permanent",
        "self_petition": True,
        "summary": ">= 3 of 10 criteria (final merits unassessed).",
    },
    {
        "code": "us",
        "country": "United States",
        "id": "eb1b",
        "pathway": "EB-1B Outstanding Professor / Researcher",
        "initial_grant": "permanent",
        "self_petition": False,
        "summary": ">= 2 of 6 criteria + 3 yrs qualifying experience + qualifying U.S. offer.",
    },
    {
        "code": "us",
        "country": "United States",
        "id": "eb2_niw",
        "pathway": "EB2-NIW National Interest Waiver",
        "initial_grant": "permanent",
        "self_petition": True,
        "summary": "Completed EB-2 advanced degree + Dhanasar 3-prong signals.",
    },
    {
        "code": "us",
        "country": "United States",
        "id": "o1a",
        "pathway": "O-1A Extraordinary Ability (Bridge)",
        "initial_grant": "temporary",
        "self_petition": False,
        "summary": ">= 3 of 8 applicable criteria (sustained acclaim / totality unassessed).",
    },
)

_NON_EMPTY_STR = {"type": "string", "minLength": 1, "pattern": r"\S"}
_YEAR_INT = {"type": "integer", "minimum": 1, "maximum": 9999}
_NON_NEG_INT = {"type": "integer", "minimum": 0}
_STR_LIST = {"type": "array", "items": _NON_EMPTY_STR}
_DATE_VALUE = {
    "oneOf": [
        _YEAR_INT,
        {"type": "string", "pattern": r"^\d{4}(-\d{2}(-\d{2})?)?$"},
    ],
    "description": "YYYY (int or string), YYYY-MM, or YYYY-MM-DD.",
}
_END_DATE_VALUE = {
    "oneOf": [
        _YEAR_INT,
        {"type": "string", "pattern": r"^(present|\d{4}(-\d{2}(-\d{2})?)?)$"},
    ],
    "description": "YYYY (int or string), YYYY-MM, YYYY-MM-DD, or 'present'.",
}


def profile_json_schema() -> dict[str, Any]:
    """Return a JSON Schema (Draft 2020-12) describing profile.yaml."""
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "borderless candidate profile",
        "description": (
            "Candidate evidence profile for borderless visa evaluation. "
            "All fields are optional; absent evidence remains unassessed."
        ),
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "name": {**_NON_EMPTY_STR, "description": "Candidate full name."},
            "nationality": {**_NON_EMPTY_STR, "description": "Current citizenship/nationality."},
            "country_of_birth": {
                **_NON_EMPTY_STR,
                "description": (
                    "Country of birth for US Visa Bulletin chargeability "
                    "(never inferred from nationality)."
                ),
            },
            "field": {**_NON_EMPTY_STR, "description": "Primary research or technical field."},
            "proposed_endeavor": {
                **_NON_EMPTY_STR,
                "description": "Concise description of proposed U.S. endeavor (used by EB2-NIW Prong 1).",
            },
            "resume": _NON_EMPTY_STR,
            "github": _NON_EMPTY_STR,
            "linkedin": _NON_EMPTY_STR,
            "website": _NON_EMPTY_STR,
            "google-scholar": _NON_EMPTY_STR,
            "education": {
                "type": "array",
                "description": (
                    "Degrees. Past years imply completion unless status is 'expected' or 'in_progress'. "
                    "Current-year or undated entries require status: 'completed' to count as completed."
                ),
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {**_NON_EMPTY_STR, "description": "Unique degree ID referenced by work_experience.education_id."},
                        "degree": _NON_EMPTY_STR,
                        "institution": _NON_EMPTY_STR,
                        "year": _YEAR_INT,
                        "status": {"type": "string", "enum": ["completed", "expected", "in_progress"]},
                    },
                },
            },
            "publications": {
                "type": "array",
                "description": "Published papers/articles. International scoring counts entries with peer_reviewed: true.",
                "items": {
                    "type": "object",
                    "properties": {
                        "title": _NON_EMPTY_STR,
                        "venue": _NON_EMPTY_STR,
                        "year": _YEAR_INT,
                        "citations": _NON_NEG_INT,
                        "peer_reviewed": {"type": "boolean"},
                        "first_author": {"type": "boolean"},
                    },
                },
            },
            "metrics": {
                "type": "object",
                "description": "Aggregate citation metrics (never overwritten; mismatches with publications emit warnings).",
                "properties": {
                    "total_citations": _NON_NEG_INT,
                    "h_index": _NON_NEG_INT,
                    "paper_count": _NON_NEG_INT,
                    "source": _NON_EMPTY_STR,
                },
            },
            "reviewing": {
                "type": "array",
                "description": "Peer-review, program committee, or judging roles.",
                "items": {
                    "type": "object",
                    "properties": {
                        "venue": _NON_EMPTY_STR,
                        "year": _YEAR_INT,
                        "role": _NON_EMPTY_STR,
                        "tier": _NON_EMPTY_STR,
                    },
                },
            },
            "awards": {
                "type": "array",
                "description": "Prizes and awards for excellence. Use scope: national|international where documented.",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": _NON_EMPTY_STR,
                        "year": _YEAR_INT,
                        "scope": _NON_EMPTY_STR,
                    },
                },
            },
            "hackathons": {
                "type": "array",
                "description": "Hackathon placements.",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": _NON_EMPTY_STR,
                        "year": _YEAR_INT,
                        "result": _NON_EMPTY_STR,
                        "scope": _NON_EMPTY_STR,
                    },
                },
            },
            "memberships": {
                "type": "array",
                "description": "Professional memberships requiring outstanding achievement judged by experts.",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": _NON_EMPTY_STR,
                        "requires_outstanding_achievement": {"type": "boolean"},
                    },
                },
            },
            "press": {
                "type": "array",
                "description": "Published material about the candidate in professional or major media.",
                "items": {
                    "type": "object",
                    "properties": {
                        "title": _NON_EMPTY_STR,
                        "major": {"type": "boolean"},
                    },
                },
            },
            "leading_roles": {
                "type": "array",
                "description": "Leading or critical roles for organizations with a distinguished reputation.",
                "items": {
                    "type": "object",
                    "properties": {
                        "role": _NON_EMPTY_STR,
                        "organization": _NON_EMPTY_STR,
                        "distinguished": {"type": "boolean"},
                        "critical_role": {"type": "boolean"},
                    },
                },
            },
            "work_experience": {
                "type": "array",
                "description": (
                    "Research, teaching, or engineering roles. For EB-1B graduate roles, link education_id "
                    "to a completed advanced degree and provide graduate_experience_evidence."
                ),
                "items": {
                    "type": "object",
                    "properties": {
                        "title": _NON_EMPTY_STR,
                        "organization": _NON_EMPTY_STR,
                        "start": _DATE_VALUE,
                        "end": _END_DATE_VALUE,
                        "description": _NON_EMPTY_STR,
                        "critical_role": {"type": "boolean"},
                        "distinguished": {"type": "boolean"},
                        "graduate_experience": {"type": "boolean"},
                        "education_id": _NON_EMPTY_STR,
                        "graduate_experience_evidence": _STR_LIST,
                    },
                },
            },
            "open_source_contributions": {
                "type": "array",
                "description": "Significant open-source projects, benchmarks, or libraries.",
                "items": {
                    "type": "object",
                    "properties": {
                        "project": _NON_EMPTY_STR,
                        "impact": _NON_EMPTY_STR,
                        "role": _NON_EMPTY_STR,
                    },
                },
            },
            "salary": {
                "type": "object",
                "description": "Comparative remuneration evidence (requires percentile + comparison metadata).",
                "properties": {
                    "amount": {"type": ["number", "null"], "minimum": 0},
                    "currency": _NON_EMPTY_STR,
                    "role": _NON_EMPTY_STR,
                    "percentile": {"type": "number", "minimum": 0, "maximum": 100},
                    "comparison_source": _NON_EMPTY_STR,
                    "comparison_field": _NON_EMPTY_STR,
                    "comparison_location": _NON_EMPTY_STR,
                },
            },
            "eb1b_job_offer": {
                "type": "object",
                "description": "Qualifying permanent/tenure-track U.S. research or teaching offer for EB-1B.",
                "properties": {
                    "employer": _NON_EMPTY_STR,
                    "country": _NON_EMPTY_STR,
                    "position_type": {
                        "type": "string",
                        "enum": ["tenured", "tenure_track", "permanent_research"],
                    },
                    "employer_type": {
                        "type": "string",
                        "enum": ["university", "higher_education", "private_research"],
                    },
                    "offer_letter": _NON_EMPTY_STR,
                    "full_time_researchers": _NON_NEG_INT,
                    "research_accomplishments": _STR_LIST,
                },
            },
            "niw_waiver": {
                "type": "object",
                "description": "EB2-NIW Prong 3 rationale and documentary evidence for waiving job offer / PERM.",
                "properties": {
                    "argument": _NON_EMPTY_STR,
                    "evidence": _STR_LIST,
                },
            },
            "timeline": {
                "type": "object",
                "description": "Optional planning milestones (not directly scored).",
                "properties": {
                    "phd_expected": _YEAR_INT,
                    "opt_end_estimate": _YEAR_INT,
                    "current_year": _NON_NEG_INT,
                    "status": _NON_EMPTY_STR,
                },
            },
        },
    }


def profile_template_yaml() -> str:
    """Return an annotated profile.yaml template usable in any directory."""
    return """# Candidate profile template for borderless (all fields optional; omit unknown facts).
# Validate: uvx borderless validate -p profile.yaml --json
# Score:    uvx borderless -p profile.yaml --json

name: Jane Doe
nationality: Canadian
country_of_birth: Canada  # optional; never inferred from nationality
field: "Machine Learning, Natural Language Processing"

proposed_endeavor: >
  Concise statement of proposed U.S. work (used for EB2-NIW Prong 1).

education:
  - id: phd_cs
    degree: Doctor of Philosophy in Computer Science
    institution: Example University
    year: 2027
    status: expected  # completed | expected | in_progress
  - id: ms_cs
    degree: Master of Science in Computer Science
    institution: Example Institute of Technology
    year: 2022
    status: completed

publications:
  - title: "Example Peer-Reviewed Paper"
    venue: NeurIPS 2025
    year: 2025
    peer_reviewed: true
    first_author: true
    citations: 18

metrics:
  total_citations: 18
  h_index: 1
  paper_count: 1
  source: Google Scholar

reviewing:
  - venue: NeurIPS
    year: 2025
    role: reviewer
    tier: "A*"

work_experience:
  - title: Graduate Research Assistant
    organization: Example University
    start: 2022-09
    end: present  # YYYY | YYYY-MM | YYYY-MM-DD | present
    critical_role: false
    distinguished: true
    description: Research summary.
    # For EB-1B graduate experience credit (8 CFR 204.5(i)(3)(ii)):
    # education_id: ms_cs
    # graduate_experience_evidence:
    #   - "Advisor letter documenting outstanding research"

open_source_contributions:
  - project: example-tool
    impact: "Adopted by external researchers and engineers"
    role: author

# Optional sections (uncomment when documented):
# awards:
#   - name: Best Paper Award
#     year: 2025
#     scope: international  # local | regional | national | international
#
# memberships:
#   - name: Selective Society Fellow
#     requires_outstanding_achievement: true
#
# press:
#   - title: "Featured in IEEE Spectrum"
#     major: true
#
# leading_roles:
#   - role: Tech Lead
#     organization: Example Labs
#     distinguished: true
#     critical_role: true
#
# salary:
#   amount: 210000
#   currency: USD
#   role: Research Scientist
#   percentile: 92
#   comparison_source: BLS OEWS / Levels.fyi
#   comparison_field: Computer and Information Research Scientists
#   comparison_location: San Francisco Bay Area, CA
#
# eb1b_job_offer:
#   employer: Example Research Lab
#   country: US
#   position_type: permanent_research  # tenured | tenure_track | permanent_research
#   employer_type: private_research    # university | higher_education | private_research
#   offer_letter: "Offer letter dated YYYY-MM-DD"
#   full_time_researchers: 5
#   research_accomplishments:
#     - "Published peer-reviewed research"
#
# niw_waiver:
#   argument: "Why waiving the job-offer and PERM requirement benefits the United States."
#   evidence:
#     - "Independent citations and open-source adoption"
"""


def load_profile_with_warnings(path: str | Path) -> tuple[dict[str, Any], list[str]]:
    """Load and validate profile.yaml while capturing UserWarnings cleanly."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", UserWarning)
        data = load_profile(path)
    return data, [str(w.message) for w in caught]


def validate_profile_detailed(target: str | Path | Any) -> dict[str, Any]:
    """Validate a profile path or parsed mapping and return structured errors/warnings."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", UserWarning)
        try:
            if isinstance(target, (str, Path)):
                load_profile(target)
            else:
                validate_profile(target)
        except (ValueError, OSError) as exc:
            return {
                "schema_version": SCHEMA_VERSION,
                "valid": False,
                "errors": [str(exc)],
                "warnings": [str(w.message) for w in caught],
            }
    return {
        "schema_version": SCHEMA_VERSION,
        "valid": True,
        "errors": [],
        "warnings": [str(w.message) for w in caught],
    }


def _criterion_to_dict(result: CriterionResult) -> dict[str, Any]:
    return {
        "id": result.criterion_id,
        "name": result.name,
        "strength": result.strength.value,
        "evidence": list(result.evidence),
    }


def _intl_to_dict(pathway: IntlPathway) -> dict[str, Any]:
    return {
        "code": pathway.country_code,
        "country": pathway.country,
        "pathway": pathway.pathway,
        "initial_grant": pathway.visa_type,
        "strength": pathway.strength.value,
        "evidence": list(pathway.evidence),
        "notes": pathway.notes,
    }


def report_to_dict(
    report: EvaluationReport,
    *,
    profile_warnings: Sequence[str] = (),
    countries: Sequence[str] | None = None,
    llm_review: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Serialize an EvaluationReport into a deterministic JSON-compatible dict."""
    selected = list(countries) if countries else None
    include_us = selected is None or "us" in selected

    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "disclaimer": DISCLAIMER,
        "candidate": {
            "name": report.name,
            "nationality": report.nationality,
            "country_of_birth": report.country_of_birth,
        },
        "scope": selected if selected is not None else ["all"],
        "warnings": list(profile_warnings),
    }

    if include_us:
        payload["us"] = {
            "eb1a": {
                "threshold_met": report.eb1a_threshold_met,
                "met_count": report.eb1a_met_count,
                "strong_count": report.eb1a_strong_count,
                "required": 3,
                "total_criteria": len(report.eb1a_results),
                "criteria": [_criterion_to_dict(r) for r in report.eb1a_results],
            },
            "eb1b": {
                "prerequisites_met": report.eb1b_prerequisites_met,
                "met_count": report.eb1b_met_count,
                "required": 2,
                "criteria": [_criterion_to_dict(r) for r in report.eb1b_results],
            },
            "eb2_niw": {
                "signals_supported": report.niw_signals_supported,
                "prongs_met": report.niw_prongs_met,
                "eb2_base": _criterion_to_dict(report.eb2_base) if report.eb2_base else None,
                "criteria": [_criterion_to_dict(r) for r in report.niw_results],
            },
            "o1a": (
                {
                    "threshold_met": report.o1a_result.strength == Strength.MODERATE,
                    **_criterion_to_dict(report.o1a_result),
                }
                if report.o1a_result
                else None
            ),
            "visa_availability": {
                "as_of": POLICY_AS_OF.isoformat(),
                "summary": visa_availability(report.country_of_birth),
            },
        }

    payload["international"] = [_intl_to_dict(p) for p in report.intl_results]

    if llm_review is not None:
        payload["llm_review"] = llm_review

    return payload


def pathways_catalog() -> dict[str, Any]:
    """Return all supported US and international pathways and country aliases."""
    international = []
    for code, items in _PATHWAYS.items():
        for name, visa_type, _rule, notes in items:
            international.append({
                "code": code,
                "country": COUNTRY_NAMES[code],
                "pathway": name,
                "initial_grant": visa_type,
                "notes": notes,
            })
    return {
        "schema_version": SCHEMA_VERSION,
        "us": list(US_PATHWAYS),
        "international": international,
        "country_codes": dict(COUNTRY_NAMES),
        "aliases": dict(COUNTRY_ALIASES),
    }
