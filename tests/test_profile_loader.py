"""Malformed evidence must fail at the profile boundary, not during scoring."""

import pytest

from borderless.profile_loader import load_profile, validate_profile


@pytest.mark.parametrize("profile,field", [
    ({"nationality": None}, "nationality"),
    ({"education": "PhD"}, "education"),
    ({"publications": ["paper"]}, "publications[0]"),
    ({"metrics": {"total_citations": True}}, "metrics.total_citations"),
    ({"salary": {"amount": float("nan")}}, "salary.amount"),
    ({"salary": {"percentile": 101}}, "salary.percentile"),
    ({"education": [{"year": "2027"}]}, "education[0].year"),
    ({"publications": [{"peer_reviewed": "false"}]}, "publications[0].peer_reviewed"),
    ({"work_experience": [{"start": "2023-02-30"}]}, "work_experience[0].start"),
    ({"work_experience": [{"start": "2024-01", "end": "2023-12"}]}, "work_experience[0].end"),
    ({"work_experience": [{"education_id": "missing"}]}, "work_experience[0].education_id"),
])
def test_invalid_fields_have_actionable_paths(profile, field):
    with pytest.raises(ValueError) as exc:
        validate_profile(profile)
    assert field in str(exc.value)


def test_optional_evidence_and_coarse_dates_remain_supported():
    assert validate_profile({}) == {}
    profile = {"salary": {"amount": None}, "work_experience": [{"start": 2023, "end": "2023-01"}]}
    assert validate_profile(profile) is profile


def test_metric_differences_are_reported_without_overwriting_sources():
    profile = {"metrics": {"paper_count": 4, "total_citations": 17, "h_index": 2},
               "publications": [{"citations": 1}, {"citations": 2}]}
    with pytest.warns(UserWarning, match="metrics.paper_count"):
        validate_profile(profile)
    assert profile["metrics"] == {"paper_count": 4, "total_citations": 17, "h_index": 2}
    with pytest.warns(UserWarning, match="Unknown profile keys"):
        validate_profile({"publicatons": []})


def test_invalid_yaml_and_top_level_shape_have_load_errors(tmp_path):
    profile = tmp_path / "profile.yaml"
    for text in ("education: [", "- PhD"):
        profile.write_text(text)
        with pytest.raises(ValueError):
            load_profile(profile)
