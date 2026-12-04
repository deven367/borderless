"""Tests for the borderless CLI."""

from click.testing import CliRunner

from borderless.cli import (
    _print_report,
    main,
)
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


