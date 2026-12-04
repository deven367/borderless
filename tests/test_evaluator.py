"""Tests for borderless."""

from borderless.criteria import CriterionResult, Strength
from borderless.evaluator import (
    evaluate,
    evaluate_eb1a,
    evaluate_eb1b,
    evaluate_eb2_base,
    evaluate_niw,
    evaluate_o1a,
)
from borderless.profile_loader import load_profile

MINIMAL_PROFILE = {
    "name": "Test User",
    "nationality": "Indian",
    "education": [
        {"degree": "Doctor of Philosophy in CS", "institution": "Test University", "year": 2027},
    ],
}


def test_load_profile(tmp_path):
    p = tmp_path / "profile.yaml"
    p.write_text("name: Alice\nnationality: Canadian\n")
    data = load_profile(p)
    assert data["name"] == "Alice"
    assert data["nationality"] == "Canadian"




def test_eb1a_empty_profile_meets_fewer_than_3():
    results = evaluate_eb1a(MINIMAL_PROFILE)
    met = sum(1 for r in results if r.strength in (Strength.MODERATE, Strength.STRONG))
    assert met < 3


def test_future_or_in_progress_degree_does_not_establish_qualification():
    from datetime import date

    from borderless.profile_loader import completed_education
    past = {"degree": "Doctor of Philosophy", "year": 2020}
    future = {"degree": "Doctor of Philosophy", "year": 9999}
    assert completed_education({"education": [past, future]}, date(2026, 10, 10)) == [past]
    assert evaluate_eb2_base({"education": [future]}).strength == Strength.WEAK
    assert evaluate_eb2_base({"education": [{**past, "status": "in_progress"}]}).strength == Strength.WEAK
    assert evaluate_eb2_base({"education": [past]}).strength == Strength.STRONG
    assert next(r for r in evaluate_eb1b({"education": [past]})
                if r.criterion_id == "eb1b_prereq").strength == Strength.NOT_MET


def test_niw_requires_base_qualification_even_when_prongs_have_signals():
    report = evaluate({
        "field": "Machine Learning", "proposed_endeavor": "Improve model robustness",
        "publications": [{"title": "A"}, {"title": "B"}, {"title": "C"}],
        "niw_waiver": {"argument": "Broader benefit beyond an individual employer",
                       "evidence": ["Government support letter"]},
    }, country="us")
    assert report.niw_prongs_met
    assert not report.niw_signals_supported
    assert report.eb2_base.strength == Strength.WEAK




def test_strong_profile_meets_3_eb1a():
    profile = {
        "name": "Strong Candidate",
        "nationality": "Indian",
        "field": "AI",
        "education": [
            {"degree": "Doctor of Philosophy in CS", "institution": "MIT", "year": 2025},
        ],
        "publications": [
            {"title": f"Paper {i}", "venue": "NeurIPS", "year": 2024, "peer_reviewed": True, "citations": 50}
            for i in range(6)
        ],
        "reviewing": [
            {"venue": "ICML", "year": 2024, "role": "reviewer", "tier": "A*"},
            {"venue": "NeurIPS", "year": 2024, "role": "reviewer", "tier": "A*"},
        ],
        "metrics": {"total_citations": 300, "h_index": 10},
        "hackathons": [
            {"name": "NeurIPS Challenge", "year": 2024, "result": "1st", "scope": "international"},
            {"name": "AAAI Challenge", "year": 2023, "result": "1st", "scope": "international"},
        ],
    }
    results = evaluate_eb1a(profile)
    met = sum(1 for r in results if r.strength in (Strength.MODERATE, Strength.STRONG))
    assert met >= 3




def test_eb1b_researcher_with_experience():
    profile = {
        **MINIMAL_PROFILE,
        "work_experience": [
            {"title": "Research Assistant", "organization": "MIT", "start": 2020, "end": "present"},
        ],
        "publications": [
            {"title": "P1", "venue": "NeurIPS", "peer_reviewed": True},
            {"title": "P2", "venue": "ICML", "peer_reviewed": True},
        ],
        "reviewing": [
            {"venue": "NeurIPS", "year": 2024, "role": "reviewer", "tier": "A*"},
        ],
    }
    results = evaluate_eb1b(profile)
    prereq = next(r for r in results if r.criterion_id == "eb1b_prereq")
    assert prereq.strength == Strength.STRONG




def test_salary_needs_comparative_evidence_and_handles_missing_amount():
    def result(salary):
        return next(r for r in evaluate_eb1a({"salary": salary}) if r.criterion_id == "eb1a_9")
    assert result({}).strength == Strength.NOT_MET
    assert result({"amount": None}).strength == Strength.NOT_MET
    assert result({"amount": 1_000_000}).strength == Strength.WEAK
    comparison = {"amount": 200_000, "comparison_source": "Local compensation survey",
                  "comparison_field": "ML researcher", "comparison_location": "Boston"}
    assert result({**comparison, "percentile": 89}).strength == Strength.WEAK
    assert result({**comparison, "percentile": 90}).strength == Strength.MODERATE
    assert result({**comparison, "percentile": 95}).strength == Strength.STRONG


def test_eb1b_requires_a_qualifying_documented_job_offer():
    p = {"work_experience": [{"title": "Research Professor", "start": 2020, "end": 2025}],
         "publications": [{"title": "A", "peer_reviewed": True}, {"title": "B", "peer_reviewed": True}]}
    offer = {"country": "US", "employer": "University", "employer_type": "university",
             "position_type": "tenure_track", "offer_letter": "signed-offer.pdf"}
    assert not evaluate(p, country="us").eb1b_prerequisites_met
    assert evaluate({**p, "eb1b_job_offer": offer}, country="us").eb1b_prerequisites_met
    assert not evaluate({**p, "eb1b_job_offer": {**offer, "country": "CA"}}, country="us").eb1b_prerequisites_met
    assert not evaluate({**p, "eb1b_job_offer": {**offer, "employer_type": "public_research"}}, country="us").eb1b_prerequisites_met
    assert evaluate({**p, "eb1b_job_offer": {**offer, "employer_type": "higher_education"}}, country="us").eb1b_prerequisites_met
    private = {**offer, "employer_type": "private_research", "full_time_researchers": 2,
               "research_accomplishments": ["Published institutional research"]}
    assert not evaluate({**p, "eb1b_job_offer": private}, country="us").eb1b_prerequisites_met
    assert evaluate({**p, "eb1b_job_offer": {**private, "full_time_researchers": 3}}, country="us").eb1b_prerequisites_met


def test_research_experience_uses_elapsed_time_without_overlap():
    from datetime import date

    from borderless.evaluator import _eval_eb1b_experience
    def met(roles, today=date(2026, 1, 1)):
        return _eval_eb1b_experience({"work_experience": [
            {"title": "Researcher", "start": start, "end": end} for start, end in roles
        ]}, today)[0]
    assert not met([("2023-12", "2026-01")])
    assert not met([("2023-01-01", "2025-01-01")] * 2)
    assert not met([("2023-01-02", "present")])
    assert met([("2023-01-01", "present")])
    assert met([("2024-02-29", "2027-02-28")], date(2027, 2, 28))
    assert not met([("2025-01-01", "2030-01-01")])


def test_waiver_benefit_requires_candidate_argument_and_documents():
    assert evaluate_niw({})[-1].strength == Strength.WEAK
    assert evaluate_niw({"education": [{"degree": "PhD", "year": 2020}]})[-1].strength == Strength.WEAK
    assert evaluate_niw({"niw_waiver": {"argument": "Public benefit"}})[-1].strength == Strength.WEAK
    assert evaluate_niw({"niw_waiver": {"argument": "Public benefit",
                                     "evidence": ["Independent support letter"]}})[-1].strength == Strength.MODERATE


def test_initial_threshold_is_independent_of_strong_ratings_and_o1a_categories():
    p = {"press": [{"title": "Coverage", "major": True}], "reviewing": [{"venue": "Journal"}],
         "publications": [{"title": "A", "peer_reviewed": True}, {"title": "B", "peer_reviewed": True}]}
    report = evaluate(p, country="us")
    assert report.eb1a_strong_count == 0
    assert report.eb1a_threshold_met
    assert report.o1a_result.strength == Strength.MODERATE
    award = CriterionResult("eb1a_1", "Award", Strength.MODERATE)
    excluded = [CriterionResult(cid, "Inapplicable", Strength.STRONG) for cid in ("eb1a_7", "eb1a_10")]
    assert evaluate_o1a([award, award, *excluded]).strength == Strength.WEAK


def test_distinguished_employer_is_not_itself_a_qualifying_role():
    roles = [{"title": "Employee", "organization": org, "distinguished": True,
              "critical_role": False} for org in ("A", "B")]
    def result(work):
        return next(r for r in evaluate_eb1a({"work_experience": work}) if r.criterion_id == "eb1a_8")
    assert result(roles).strength == Strength.NOT_MET
    assert result([{**roles[0], "critical_role": True}, roles[1]]).strength == Strength.MODERATE
    assert result([{**r, "critical_role": True} for r in roles]).strength == Strength.STRONG
    assert result([{**roles[0], "critical_role": True, "distinguished": False}]).strength == Strength.WEAK
    assert result([{"critical_role": True, "distinguished": True}]).strength == Strength.WEAK


def test_graduate_credit_needs_the_completed_advanced_degree_not_a_prior_bachelor():
    from datetime import date

    from borderless.evaluator import _eval_eb1b_experience
    work = {"title": "Graduate Research Assistant", "start": "2017-10-10", "end": "2020-10-10",
            "graduate_experience": True, "education_id": "degree",
            "graduate_experience_evidence": ["Academic research recognition letter"]}
    profile = {"education": [{"id": "degree", "degree": "Bachelor of Science", "year": 2017}],
               "work_experience": [work]}
    today = date(2026, 10, 10)
    assert not _eval_eb1b_experience(profile, today)[0]
    profile["education"] = [{"id": "degree", "degree": "PhD", "year": 2020}]
    assert _eval_eb1b_experience(profile, today)[0]
    ordinary = {"work_experience": [{"title": work["title"], "start": work["start"], "end": work["end"],
                                    "graduate_experience": False}]}
    assert _eval_eb1b_experience(ordinary, today)[0]
    undergrad = {"work_experience": [{"title": "Undergraduate Research Assistant",
                                      "start": "2017-10-10", "end": "2020-10-10"}]}
    assert _eval_eb1b_experience(undergrad, today)[0]
