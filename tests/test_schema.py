"""Tests for schema, structured validation, JSON serialization, and static assets."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from borderless.evaluator import evaluate
from borderless.intl_visas import COUNTRY_NAMES, _PATHWAYS
from borderless.profile_loader import _LISTS, _MAPPINGS, _SCALARS
from borderless.schema import (
    SCHEMA_VERSION,
    load_profile_with_warnings,
    pathways_catalog,
    profile_json_schema,
    profile_template_yaml,
    report_to_dict,
    validate_profile_detailed,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_json_schema_stays_in_sync_with_profile_loader():
    schema = profile_json_schema()
    props = schema["properties"]
    expected_top_keys = set(_SCALARS) | set(_LISTS) | set(_MAPPINGS)
    assert set(props) == expected_top_keys

    for section, fields in _MAPPINGS.items():
        assert set(props[section]["properties"]) == set(fields)
    for section, fields in _LISTS.items():
        assert set(props[section]["items"]["properties"]) == set(fields)


def test_profile_template_yaml_is_valid_and_warning_free():
    raw = profile_template_yaml()
    parsed = yaml.safe_load(raw)
    result = validate_profile_detailed(parsed)
    assert result["valid"] is True
    assert result["errors"] == []
    assert result["warnings"] == []


def test_validate_profile_detailed_captures_warnings_and_errors(tmp_path):
    warn_file = tmp_path / "warn.yaml"
    warn_file.write_text(
        "name: Jane\nextra_field: 1\npublications:\n  - title: P\n    citations: 5\n"
        "metrics:\n  total_citations: 99\n  paper_count: 1\n",
        encoding="utf-8",
    )
    res = validate_profile_detailed(warn_file)
    assert res["valid"] is True
    assert res["errors"] == []
    assert len(res["warnings"]) == 2

    bad_file = tmp_path / "bad.yaml"
    bad_file.write_text("salary:\n  percentile: 150\n", encoding="utf-8")
    bad_res = validate_profile_detailed(bad_file)
    assert bad_res["valid"] is False
    assert "salary.percentile" in bad_res["errors"][0]

    missing_res = validate_profile_detailed(tmp_path / "missing.yaml")
    assert missing_res["valid"] is False
    assert "Profile not found" in missing_res["errors"][0]


def test_load_profile_with_warnings_captures_user_warnings(tmp_path):
    p = tmp_path / "profile.yaml"
    p.write_text("name: Jane\nunknown_key: hi\n", encoding="utf-8")
    data, warns = load_profile_with_warnings(p)
    assert data["name"] == "Jane"
    assert any("unknown_key" in w for w in warns)


def test_report_to_dict_scopes_and_llm_review():
    profile = {
        "name": "Jane Doe",
        "nationality": "Canadian",
        "country_of_birth": "Canada",
        "education": [{"id": "ms", "degree": "MS CS", "institution": "U", "year": 2022, "status": "completed"}],
    }
    full = report_to_dict(
        evaluate(profile),
        profile_warnings=["sample warning"],
        llm_review={"provider": "openai", "model": "gpt-5", "analysis": "Looks good."},
    )
    assert full["schema_version"] == SCHEMA_VERSION
    assert full["warnings"] == ["sample warning"]
    assert full["scope"] == ["all"]
    assert "us" in full
    assert full["us"]["eb1a"]["total_criteria"] == 10
    assert full["us"]["o1a"]["id"] == "o1a"
    assert len(full["international"]) == sum(len(v) for v in _PATHWAYS.values())
    assert full["llm_review"]["analysis"] == "Looks good."

    us_only = report_to_dict(evaluate(profile, country="us"), countries=["us"])
    assert "us" in us_only
    assert us_only["international"] == []

    eu_only = report_to_dict(evaluate(profile, country=["uk", "fr"]), countries=["uk", "fr"])
    assert "us" not in eu_only
    assert [p["code"] for p in eu_only["international"]] == ["uk", "fr"]

    mixed = report_to_dict(evaluate(profile, country=["us", "ca"]), countries=["us", "ca"])
    assert "us" in mixed
    assert all(p["code"] == "ca" for p in mixed["international"])
    assert len(mixed["international"]) == 2


def test_pathways_catalog_matches_registry():
    catalog = pathways_catalog()
    assert catalog["schema_version"] == SCHEMA_VERSION
    assert len(catalog["us"]) == 4
    assert len(catalog["international"]) == sum(len(v) for v in _PATHWAYS.values())
    assert set(catalog["country_codes"]) == set(COUNTRY_NAMES)
    assert catalog["aliases"]["dubai"] == "ae"


def test_static_docs_page_has_valid_embedded_json():
    docs_html = (REPO_ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    assert "__EXAMPLE_REPORT_JSON__" not in docs_html
    assert "__PATHWAYS_CATALOG_JSON__" not in docs_html
    assert "const EXAMPLE_REPORT = {" in docs_html
    assert "const PATHWAYS_CATALOG = {" in docs_html
    assert (REPO_ROOT / "SKILL.md").exists()
    extracted = {}
    for marker in ("const EXAMPLE_REPORT = ", "const PATHWAYS_CATALOG = "):
        start = docs_html.index(marker) + len(marker)
        end = docs_html.index(";\n", start)
        payload = json.loads(docs_html[start:end].replace("<\\/", "</"))
        assert payload["schema_version"] == SCHEMA_VERSION
        extracted[marker] = payload
    assert extracted["const PATHWAYS_CATALOG = "] == pathways_catalog()


def test_evaluate_accepts_country_sequences_and_empty_list():
    profile = {"name": "Jane", "nationality": "Canadian"}
    all_intl = evaluate(profile).intl_results
    assert len(evaluate(profile, country=[]).intl_results) == len(all_intl)
    assert evaluate(profile, country=["us"]).intl_results == []
    dedup = evaluate(profile, country=["us", "fr", "fr", "uk"])
    assert [p.country_code for p in dedup.intl_results] == ["fr", "uk"]


def test_schema_accepts_integer_years_and_rejects_whitespace_pattern():
    schema = profile_json_schema()
    work_props = schema["properties"]["work_experience"]["items"]["properties"]
    assert any(opt.get("type") == "integer" for opt in work_props["start"]["oneOf"])
    assert any(opt.get("type") == "integer" for opt in work_props["end"]["oneOf"])
    assert schema["properties"]["name"]["pattern"] == r"\S"
