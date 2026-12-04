"""Tests for the borderless CLI."""

from __future__ import annotations

import json
import warnings
from unittest.mock import patch

from click.testing import CliRunner

from borderless.cli import _print_report, main
from borderless.evaluator import evaluate

MINIMAL_PROFILE = {
    "name": "Test User",
    "nationality": "Indian",
    "education": [
        {"degree": "Doctor of Philosophy in CS", "institution": "Test University", "year": 2027},
    ],
}


def test_print_report_us_only(capsys):
    report = evaluate(MINIMAL_PROFILE, country="us")
    _print_report(report, country="us")
    out = capsys.readouterr().out
    assert "EB-1A" in out
    assert "International Alternatives" not in out


def test_print_report_single_country(capsys):
    report = evaluate(MINIMAL_PROFILE, country="fr")
    _print_report(report, country="fr")
    out = capsys.readouterr().out
    assert "France" in out
    assert "EB-1A" not in out


def test_print_report_multiple_countries(capsys):
    report = evaluate(MINIMAL_PROFILE, country=["uk", "fr"])
    _print_report(report, country=["uk", "fr"])
    out = capsys.readouterr().out
    assert "United Kingdom" in out
    assert "France" in out
    assert "EB-1A" not in out


def test_main_runs_without_review(tmp_path):
    profile = tmp_path / "profile.yaml"
    profile.write_text("name: Test User\nnationality: Indian\n")
    result = CliRunner().invoke(main, ["-p", str(profile)])
    assert result.exit_code == 0
    assert "EB-1A" in result.output


def test_main_country_filter(tmp_path):
    profile = tmp_path / "profile.yaml"
    profile.write_text("name: Test User\nnationality: Indian\n")
    result = CliRunner().invoke(main, ["-p", str(profile), "--country", "fr"])
    assert result.exit_code == 0
    assert "France" in result.output


def test_main_json_and_repeatable_countries(tmp_path):
    profile = tmp_path / "profile.yaml"
    profile.write_text("name: Test User\nnationality: Indian\nextra_unknown: yes\n")
    with warnings.catch_warnings(record=True) as leaked:
        warnings.simplefilter("always", UserWarning)
        result = CliRunner().invoke(
            main,
            ["-p", str(profile), "--country", "uk", "--country", "fr", "--country", "uk", "--json"],
        )
    assert result.exit_code == 0
    assert leaked == []
    payload = json.loads(result.output)
    assert payload["schema_version"] == "1"
    assert "us" not in payload
    assert [p["code"] for p in payload["international"]] == ["uk", "fr"]
    assert any("extra_unknown" in w for w in payload["warnings"])


def test_misplaced_group_option_before_subcommand_fails_clearly(tmp_path):
    profile = tmp_path / "foo.yaml"
    profile.write_text("name: Test User\n")
    res = CliRunner().invoke(main, ["-p", str(profile), "validate"])
    assert res.exit_code == 2
    assert "after the 'validate' subcommand" in res.output


def test_main_json_error_returns_json_and_nonzero(tmp_path):
    result = CliRunner().invoke(main, ["-p", str(tmp_path / "missing.yaml"), "--json"])
    assert result.exit_code == 1
    payload = json.loads(result.output)
    assert "Profile not found" in payload["error"]


def test_main_json_with_review(tmp_path):
    profile = tmp_path / "profile.yaml"
    profile.write_text("name: Test User\nnationality: Indian\n")
    with patch("borderless.llm_review.llm_review", return_value="Mock analysis"):
        result = CliRunner().invoke(main, ["-p", str(profile), "--country", "us", "--review", "--json"])
    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["llm_review"]["analysis"] == "Mock analysis"
    assert payload["llm_review"]["model"] is not None


def test_main_json_review_error_returns_json(tmp_path):
    profile = tmp_path / "profile.yaml"
    profile.write_text("name: Test User\nnationality: Indian\n")
    with patch("borderless.llm_review.llm_review", side_effect=ValueError("missing key")):
        result = CliRunner().invoke(main, ["-p", str(profile), "--review", "--json"])
    assert result.exit_code == 1
    assert json.loads(result.output)["error"] == "missing key"


def test_schema_subcommand_works_without_profile_yaml(tmp_path):
    runner = CliRunner()
    with runner.isolated_filesystem(temp_dir=tmp_path):
        res_json = runner.invoke(main, ["schema"])
        assert res_json.exit_code == 0
        schema = json.loads(res_json.output)
        assert schema["type"] == "object"
        assert "publications" in schema["properties"]

        res_yaml = runner.invoke(main, ["schema", "--format", "yaml"])
        assert res_yaml.exit_code == 0
        assert "proposed_endeavor:" in res_yaml.output


def test_validate_subcommand_text_and_json(tmp_path):
    valid = tmp_path / "valid.yaml"
    valid.write_text("name: Test User\nextra: 1\n")
    invalid = tmp_path / "invalid.yaml"
    invalid.write_text("salary:\n  percentile: 999\n")

    runner = CliRunner()
    res_ok = runner.invoke(main, ["validate", "-p", str(valid), "--json"])
    assert res_ok.exit_code == 0
    assert json.loads(res_ok.output)["valid"] is True
    assert len(json.loads(res_ok.output)["warnings"]) == 1

    res_ok_text = runner.invoke(main, ["validate", "-p", str(valid)])
    assert res_ok_text.exit_code == 0
    assert "Valid profile" in res_ok_text.output
    assert "Warning:" in res_ok_text.output

    res_bad = runner.invoke(main, ["validate", "-p", str(invalid), "--json"])
    assert res_bad.exit_code == 1
    assert json.loads(res_bad.output)["valid"] is False

    res_bad_text = runner.invoke(main, ["validate", "-p", str(invalid)])
    assert res_bad_text.exit_code == 1
    assert "Error:" in res_bad_text.output


def test_pathways_subcommand_text_and_json(tmp_path):
    runner = CliRunner()
    with runner.isolated_filesystem(temp_dir=tmp_path):
        res_json = runner.invoke(main, ["pathways", "--json"])
        assert res_json.exit_code == 0
        data = json.loads(res_json.output)
        assert len(data["us"]) == 4
        assert "au" in data["country_codes"]

        res_text = runner.invoke(main, ["pathways"])
        assert res_text.exit_code == 0
        assert "EB-1A Extraordinary Ability" in res_text.output
        assert "Australia" in res_text.output
