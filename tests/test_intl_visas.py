"""Tests for international visa pathway scoring."""

import pytest

from borderless.criteria import Strength
from borderless.evaluator import evaluate
from borderless.intl_visas import (
    evaluate_international,
    resolve_country,
)

STEM_PHD_PROFILE = {
    "name": "Researcher",
    "nationality": "Indian",
    "field": "Machine Learning, NLP",
    "education": [
        {"degree": "Doctor of Philosophy in Computer Science", "institution": "MIT", "year": 2027, "status": "expected"},
    ],
    "publications": [
        {"title": f"Paper {i}", "venue": "NeurIPS", "year": 2024, "peer_reviewed": True, "citations": 10}
        for i in range(5)
    ],
    "reviewing": [
        {"venue": "ICML", "year": 2024, "role": "reviewer", "tier": "A*"},
        {"venue": "NeurIPS", "year": 2024, "role": "reviewer", "tier": "A*"},
    ],
    "metrics": {"total_citations": 50, "h_index": 4},
}




def test_resolve_country_codes_and_aliases():
    assert resolve_country("fr") == "fr"
    assert resolve_country("dubai") == "ae"
    assert resolve_country("USA") == "us"
    with pytest.raises(ValueError, match="Unknown country"):
        resolve_country("mars")




def test_evaluate_international_single_country():
    results = evaluate_international(STEM_PHD_PROFILE, us_met=3, us_strong=1, country="fr")
    assert results[0].country_code == "fr"
    assert results[0].country == "France"




def test_strong_us_profile_gets_moderate_or_strong_intl():
    results = evaluate_international(STEM_PHD_PROFILE, us_met=3, us_strong=1)
    au = next(r for r in results if r.country_code == "au")
    fr = next(r for r in results if r.country_code == "fr")
    assert au.strength in (Strength.MODERATE, Strength.STRONG)
    assert fr.strength in (Strength.MODERATE, Strength.STRONG)


def test_minimal_profile_gets_weaker_scores():
    minimal = {
        "name": "Test",
        "nationality": "Indian",
        "education": [{"degree": "Bachelor of Technology", "institution": "Test U", "year": 2020}],
    }
    results = evaluate_international(minimal)
    au = next(r for r in results if r.country_code == "au")
    assert au.strength in (Strength.NOT_MET, Strength.WEAK)


def test_evaluate_country_filter_us():
    report = evaluate(STEM_PHD_PROFILE, country="us")
    assert report.intl_results == []


def test_evaluate_country_filter_france():
    report = evaluate(STEM_PHD_PROFILE, country="fr")
    assert report.intl_results[0].country_code == "fr"




def test_initial_residence_is_distinct_from_settlement_and_mixed_routes():
    canadian = evaluate_international({}, country="ca")
    assert {p.visa_type for p in canadian} == {"permanent", "temporary"}
    assert len({p.pathway for p in canadian}) == 2
    assert evaluate_international({}, country="uk")[0].visa_type == "temporary"
    german = evaluate_international({}, country="de")
    assert {p.visa_type for p in german} == {"temporary", "bridge"}
    old_degree = {"education": [{"degree": "PhD", "year": 2010}]}
    dutch = evaluate_international(old_degree, country="nl")
    assert next(p for p in dutch if p.visa_type == "bridge").strength == Strength.NOT_MET


def test_unreviewed_publications_do_not_supply_reviewed_talent_signals():
    publications = [{"title": str(i), "citations": 5, "peer_reviewed": False} for i in range(4)]
    profile = {"publications": publications}
    assert evaluate_international(profile, country="au")[0].strength == Strength.NOT_MET
    reviewed = [{**pub, "peer_reviewed": True} for pub in publications]
    assert evaluate_international({"publications": reviewed}, country="au")[0].strength == Strength.MODERATE


def test_country_fit_uses_completed_degrees_and_country_specific_publication_thresholds():
    for code, count, expected in (
        ("it", 1, Strength.WEAK), ("it", 2, Strength.MODERATE),
        ("gr", 2, Strength.WEAK), ("gr", 3, Strength.MODERATE),
    ):
        profile = {"education": [{"degree": "PhD", "year": 2020}],
                   "publications": [{"peer_reviewed": True} for _ in range(count)]}
        assert evaluate_international(profile, country=code)[0].strength == expected
    future = {"education": [{"degree": "PhD", "year": 9999}], "field": "Machine Learning"}
    assert evaluate_international(future, country="nz")[0].strength == Strength.NOT_MET
