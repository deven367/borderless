"""Tests for markdown report generation."""

def test_borderless_report_cli(tmp_path):
    profile = tmp_path / "profile.yaml"
    profile.write_text("name: Alice\nnationality: Canadian\n")
    out = tmp_path / "report.md"

    from click.testing import CliRunner

    from borderless.markdown_report import main

    runner = CliRunner()
    result = runner.invoke(main, ["-p", str(profile), "-o", str(out)])
    assert result.exit_code == 0
    content = out.read_text()
    assert "Alice" in content
    assert "Canadian" in content
