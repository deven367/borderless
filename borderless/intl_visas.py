"""International visa pathway heuristics for researchers.

Given the same profile evidence used for US evaluation, scores likely fit
for skilled-migration and talent visas in other countries. Nuanced country-
specific advice is delegated to the LLM --review step.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Sequence

from .criteria import Strength
from .profile_loader import completed_education

# ISO-style codes → display names. Used by CLI --country flag.
COUNTRY_NAMES: dict[str, str] = {
    "us": "United States",
    "au": "Australia",
    "nz": "New Zealand",
    "uk": "United Kingdom",
    "ca": "Canada",
    "de": "Germany",
    "nl": "Netherlands",
    "fr": "France",
    "it": "Italy",
    "gr": "Greece",
    "ae": "United Arab Emirates",
    "sg": "Singapore",
    "kr": "South Korea",
    "ch": "Switzerland",
    "jp": "Japan",
    "mx": "Mexico"
}

# Aliases accepted by --country (e.g. "dubai" → "ae")
COUNTRY_ALIASES: dict[str, str] = {
    "usa": "us",
    "america": "us",
    "united states": "us",
    "britain": "uk",
    "england": "uk",
    "uae": "ae",
    "dubai": "ae",
    "emirates": "ae",
    "korea": "kr",
    "south korea": "kr",
    "holland": "nl",
    "netherlands": "nl",
    "switzerland": "ch",
    "japan": "jp",
    "greece": "gr",
    "italy": "it",
    "france": "fr",
    "germany": "de",
    "australia": "au",
    "canada": "ca",
    "singapore": "sg",
    "mexico": "mx"
}


def resolve_country(value: str | None) -> str | None:
    """Normalize a --country value to a canonical country code."""
    if value is None:
        return None
    key = value.strip().lower()
    if key in COUNTRY_NAMES:
        return key
    if key in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[key]
    raise ValueError(
        f"Unknown country {value!r}. "
        f"Choose from: {', '.join(sorted(COUNTRY_NAMES))} "
        f"(aliases: {', '.join(sorted(COUNTRY_ALIASES))})"
    )


@dataclass
class IntlPathway:
    """A single international visa pathway assessment."""

    country_code: str
    country: str
    pathway: str
    visa_type: str  # "permanent", "temporary", or "bridge"
    strength: Strength
    evidence: list[str]
    notes: str = ""


def _pub_count(profile: dict) -> int:
    return sum(
        1 for pub in profile.get("publications") or []
        if isinstance(pub, dict) and pub.get("peer_reviewed") is True
    )


def _citations(profile: dict) -> int:
    metrics = profile.get("metrics") or {}
    if metrics.get("total_citations") is not None:
        return int(metrics["total_citations"])
    pubs = profile.get("publications") or []
    return sum(int(p.get("citations") or 0) for p in pubs if isinstance(p, dict))


def _has_phd(education: list[dict]) -> bool:
    for edu in education:
        degree = (edu.get("degree") or "").lower()
        if "phd" in degree or "doctor" in degree:
            return True
    return False


def _review_count(profile: dict) -> int:
    return len(profile.get("reviewing") or [])


def _is_stem_field(profile: dict) -> bool:
    field = (profile.get("field") or "").lower()
    keywords = (
        "computer", "machine learning", "artificial intelligence", "nlp",
        "data science", "engineering", "science", "research", "robotics",
    )
    return any(k in field for k in keywords)


def _talent_score(
    pubs: int, cites: int, reviews: int, phd: bool, us_met: int, us_strong: int,
) -> tuple[Strength, list[str]]:
    """Shared signal for talent-style visas."""
    evidence: list[str] = []

    if phd:
        evidence.append("Completed doctorate")
    if pubs:
        evidence.append(f"{pubs} peer-reviewed publications")
    if cites:
        evidence.append(f"{cites} citations")
    if reviews:
        evidence.append(f"Reviewer for {reviews} venues")
    if us_met:
        evidence.append(f"US extraordinary-ability criteria at moderate+: {us_met}/10")

    if us_met >= 3 and us_strong >= 1:
        return Strength.STRONG, evidence
    if (phd and pubs >= 3) or (pubs >= 4 and cites >= 20) or us_met >= 2:
        return Strength.MODERATE, evidence
    if phd or pubs >= 2:
        return Strength.WEAK, evidence
    return Strength.NOT_MET, evidence


def _pathway(
    code: str,
    pathway: str,
    visa_type: str,
    strength: Strength,
    evidence: list[str],
    notes: str,
) -> IntlPathway:
    if visa_type != "permanent":
        notes += " Initial grant is not permanent residence; later settlement has separate requirements."
    return IntlPathway(
        country_code=code,
        country=COUNTRY_NAMES[code],
        pathway=pathway,
        visa_type=visa_type,
        strength=strength,
        evidence=evidence,
        notes=notes,
    )


# Pathway metadata is separate from shared, directional scoring rules.
# Tuple fields: name, initial residence type, scoring rule, requirements.
_PATHWAYS = {
    "au": (("National Innovation (subclass 858)", "permanent", "talent",
            "Invitation following an EOI and eligible Form 1000 nomination required; fit is not application eligibility. "
            "Source: https://immi.homeaffairs.gov.au/visas/getting-a-visa/visa-listing/national-innovation-visa-858"),),
    "nz": (("Skilled Migrant / Green List", "permanent", "stem",
            "Points-based SMC or job on Green List; smaller market than AU/CA."),),
    "uk": (("Global Talent Visa", "temporary", "talent",
            "Endorsement from approved body (e.g., UKRI, Royal Society, Tech Nation successor)."),),
    "ca": (
        ("Express Entry", "permanent", "canada",
         "Qualifying work experience, language scores and competitive CRS required."),
        ("Global Talent Stream", "temporary", "canada",
         "Qualifying employer and work-permit application required."),
    ),
    "de": (
        ("EU Blue Card", "temporary", "blue_card",
         "Recognized qualifications, qualifying job offer and salary threshold required."),
        ("Opportunity Card (Chancenkarte)", "bridge", "blue_card",
         "Qualification or points route, funding and other job-search requirements apply."),
    ),
    "nl": (
        ("Highly Skilled Migrant", "temporary", "worker", "Recognized sponsor and salary threshold required."),
        ("Orientation Year", "bridge", "recent",
         "Qualifying graduation/research within three years required; foreign-degree institution, "
         "ranking, language and diploma-evaluation conditions must be verified. "
         "Source: https://ind.nl/en/residence-permits/work/residence-permit-for-orientation-year"),
    ),
    "fr": (("Passeport Talent (Chercheur) / EU Blue Card", "temporary", "talent",
            "4-year renewable permit for researchers; job contract or hosting agreement required."),),
    "it": (("EU Blue Card / Permesso di Soggiorno per Lavoro", "temporary", "papers2",
            "Employer-sponsored; EU Blue Card for salary threshold + degree recognition."),),
    "gr": (("EU Blue Card / Researcher Residence Permit", "temporary", "papers3",
            "Employer or research institution sponsorship; EU Blue Card for qualified roles."),),
    "ae": (("Golden Visa (Scientists/Talents) / Employment Visa", "temporary", "golden",
            "10-year Golden Visa for scientists/researchers; standard route is employer-sponsored work visa."),),
    "sg": (("Employment Pass / Tech.Pass", "temporary", "papers3",
            "Employer-sponsored EP is standard; Tech.Pass for senior tech leaders."),),
    "kr": (("E-7 Professional / F-2 Points Residence", "temporary", "stem",
            "E-7 requires sponsoring employer; F-2 points for long-term residence."),),
    "ch": (("B Permit (Specialists) / L Permit", "temporary", "papers2",
            "Employer must prove no Swiss/EU candidate available; quotas apply for non-EU nationals."),),
    "jp": (("Highly Skilled Professional (HSP) / Engineer Visa", "temporary", "papers3",
            "HSP uses points system (education, salary, research); 70+ points for preferential treatment."),),
    "mx": (("Temporary Resident Visa (Professional) / INM Work Permit", "temporary", "stem",
            "Employer sponsorship required; path to permanent residency after 4 years of temporary status."),),
}


def _pathway_strength(rule: str, signals: dict, talent: Strength) -> Strength:
    phd, pubs, cites = signals["phd"], signals["pubs"], signals["cites"]
    if rule == "talent":
        return talent
    if rule == "recent":
        return Strength.WEAK if signals["recent"] else Strength.NOT_MET
    if rule == "worker":
        return Strength.MODERATE if phd else Strength.WEAK
    if rule == "canada":
        return Strength.MODERATE if phd else Strength.WEAK if pubs >= 2 else Strength.NOT_MET
    if rule == "blue_card":
        return Strength.MODERATE if phd else Strength.WEAK if signals["stem"] else Strength.NOT_MET
    if rule == "golden":
        return Strength.MODERATE if pubs >= 3 or cites >= 20 else Strength.WEAK if phd else Strength.NOT_MET
    if rule == "stem":
        supported = phd and signals["stem"]
    elif rule == "papers2":
        supported = phd and pubs >= 2
    elif rule == "papers3":
        supported = phd and pubs >= 3
    else:
        raise ValueError(f"Unknown international scoring rule: {rule}")
    return Strength.MODERATE if supported else Strength.WEAK if phd else Strength.NOT_MET


def evaluate_international(
    profile: dict,
    us_met: int = 0,
    us_strong: int = 0,
    country: str | Sequence[str] | None = None,
) -> list[IntlPathway]:
    """Score international pathways, optionally for one or more countries."""
    education = completed_education(profile)
    pubs, cites, reviews = _pub_count(profile), _citations(profile), _review_count(profile)
    phd = _has_phd(education)
    signals = {
        "phd": phd, "pubs": pubs, "cites": cites, "stem": _is_stem_field(profile),
        # ponytail: year-level recency; use exact graduation/research dates for a precise Dutch assessment.
        "recent": any((e.get("year") or 0) >= date.today().year - 3 for e in education),
    }
    talent, evidence = _talent_score(pubs, cites, reviews, phd, us_met, us_strong)
    if profile.get("field"):
        evidence.append(f"Field: {profile['field']}")
    if country is None:
        codes = list(_PATHWAYS)
    elif isinstance(country, str):
        codes = [country]
    else:
        codes = list(dict.fromkeys(c for c in country if c != "us"))
    results = []
    for code in codes:
        for name, kind, rule, notes in _PATHWAYS.get(code, ()):
            results.append(_pathway(
                code, name, kind, _pathway_strength(rule, signals, talent), evidence.copy(), notes,
            ))
    return results
