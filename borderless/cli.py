"""CLI for borderless."""

from __future__ import annotations

from pathlib import Path

import click
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .cli_options import common_options
from .criteria import CriterionResult, Strength
from .evaluator import EvaluationReport, evaluate
from .intl_visas import COUNTRY_NAMES, resolve_country
from .policy import visa_availability
from .profile_loader import load_profile

console = Console()

STRENGTH_STYLE = {
    Strength.NOT_MET: ("Not Met", "red"),
    Strength.WEAK: ("Weak", "yellow"),
    Strength.MODERATE: ("Moderate", "cyan"),
    Strength.STRONG: ("Strong", "green"),
}


def _strength_text(s: Strength) -> Text:
    label, color = STRENGTH_STYLE[s]
    return Text(label, style=f"bold {color}")


def _criteria_table(
    title: str,
    results: list[CriterionResult],
    numbered: bool = False,
) -> Table:
    """Generic table builder for any list of CriterionResults."""
    table = Table(title=title, show_lines=True, title_style="bold magenta")
    if numbered:
        table.add_column("#", style="dim", width=4)
    table.add_column("Criterion", min_width=30)
    table.add_column("Strength", width=10, justify="center")
    table.add_column("Evidence", ratio=3)

    for i, r in enumerate(results, 1):
        evidence_str = "\n".join(r.evidence) if r.evidence else "-"
        row = [str(i)] if numbered else []
        row += [r.name, _strength_text(r.strength), evidence_str]
        table.add_row(*row)

    return table


def _print_summary(report: EvaluationReport) -> None:
    rows = [
        ("EB-1A (self-petition)",
         "green" if report.eb1a_threshold_met else "yellow",
         "Threshold signals; merits pending" if report.eb1a_threshold_met else "Strengthen evidence"),
        ("EB-1B (employer-sponsored)",
         "green" if report.eb1b_prerequisites_met else "yellow",
         "Prerequisites supported; review pending" if report.eb1b_prerequisites_met else "Assess prerequisites / criteria"),
        ("EB2-NIW (self-petition)",
         "green" if report.niw_signals_supported else "yellow",
         "Qualification + prong signals present" if report.niw_signals_supported else "Assess qualification / prongs"),
        ("O-1A (nonimmigrant bridge)",
         "cyan" if report.o1a_result and report.o1a_result.strength == Strength.MODERATE else "yellow",
         "Threshold signals; totality pending" if report.o1a_result and report.o1a_result.strength == Strength.MODERATE else "Build evidence"),
    ]

    table = Table(title="US Visa Category Summary", show_lines=True, title_style="bold bright_blue")
    table.add_column("Category", min_width=40)
    table.add_column("Status", width=35, justify="center")
    for name, color, status in rows:
        table.add_row(name, Text(status, style=f"bold {color}"))

    console.print()
    console.print(table)
    console.print()


def _print_eb1a(report: EvaluationReport) -> None:
    met, needed = report.eb1a_met_count, 3
    color = "green" if met >= needed else "red"

    console.print(_criteria_table(
        "EB-1A Extraordinary Ability (need >= 3 of 10 criteria)",
        report.eb1a_results,
        numbered=True,
    ))
    console.print(
        f"\n  Criteria met (moderate+): [{color}]{met}/{needed}[/{color}]"
        f"  |  Strong: {report.eb1a_strong_count}"
    )
    if report.eb1a_threshold_met:
        console.print("  [cyan]Initial EB-1A evidence threshold has heuristic signals.[/cyan] Final merits remain unassessed.\n")
    else:
        console.print(f"  [yellow]Initial EB-1A threshold: need signals for {needed - met} more criteria.[/yellow]\n")


def _print_eb1b(report: EvaluationReport) -> None:
    met, needed = report.eb1b_met_count, 2
    color = "green" if met >= needed else "red"

    console.print(_criteria_table(
        "EB-1B Outstanding Professor/Researcher (need >= 2 of 6 criteria + employer)",
        report.eb1b_results,
    ))
    console.print(f"\n  Criteria met (moderate+): [{color}]{met}/{needed}[/{color}]")

    if report.eb1b_prerequisites_met:
        console.print("  [cyan]EB-1B prerequisite and criterion signals present; recognition assessment pending.[/cyan]\n")
    else:
        prereq = next((r for r in report.eb1b_results if r.criterion_id == "eb1b_prereq"), None)
        job = next((r for r in report.eb1b_results if r.criterion_id == "eb1b_job"), None)
        notes = []
        if prereq and prereq.strength == Strength.NOT_MET:
            notes.append("need 3+ years research experience")
        if met < needed:
            notes.append(f"need {needed - met} more criteria")
        if job and job.strength not in (Strength.MODERATE, Strength.STRONG):
            notes.append("need a qualifying documented U.S. job offer")
        console.print(f"  [yellow bold]EB-1B gaps: {'; '.join(notes)}.[/yellow bold]\n")


def _print_niw(report: EvaluationReport) -> None:
    console.print(_criteria_table(
        "EB2-NIW National Interest Waiver (Dhanasar 3-prong test)",
        report.niw_results,
    ))

    if report.eb2_base and report.eb2_base.strength == Strength.STRONG:
        console.print("  [green]EB-2 base qualification: supported by advanced degree[/green]")
    else:
        console.print("  [yellow]EB-2 base qualification: not established; assess degree equivalence or exceptional ability[/yellow]")

    if report.niw_prongs_met:
        console.print("  [green]NIW prong signals present; attorney review still required.[/green]\n")
    else:
        console.print("  [yellow]NIW Dhanasar test: strengthen weak or unassessed prongs.[/yellow]\n")


def _print_o1a(report: EvaluationReport) -> None:
    r = report.o1a_result
    if not r:
        return
    console.print(
        Panel(
            f"Strength: [bold]{STRENGTH_STYLE[r.strength][0]}[/bold]\n"
            + "\n".join(r.evidence),
            title="O-1A Extraordinary Ability (Nonimmigrant Bridge Strategy)",
            title_align="left",
            border_style="cyan",
        )
    )


def _print_intl_overview(report: EvaluationReport) -> None:
    if not report.intl_results:
        return

    table = Table(
        title="International Alternatives (given US visa uncertainty)",
        show_lines=True,
        title_style="bold bright_cyan",
    )
    table.add_column("Code", width=6)
    table.add_column("Country", min_width=14)
    table.add_column("Pathway", min_width=28)
    table.add_column("Type", width=10)
    table.add_column("Fit", width=10, justify="center")

    for p in report.intl_results:
        table.add_row(
            p.country_code,
            p.country,
            p.pathway,
            p.visa_type,
            _strength_text(p.strength),
        )

    console.print()
    console.print(table)
    console.print(
        "  [dim]Use --country <code> for details (e.g. --country fr, --country ae, --country us)[/dim]\n"
    )


def _print_intl_country(report: EvaluationReport, country_code: str) -> None:
    pathways = [p for p in report.intl_results if p.country_code == country_code]
    if not pathways:
        console.print(f"[red]No pathways found for country code {country_code!r}.[/red]")
        return

    for p in pathways:
        evidence_lines = "\n".join(f"  • {e}" for e in p.evidence) if p.evidence else "  • none"
        body = (
            f"[bold]Pathway:[/bold] {p.pathway}\n"
            f"[bold]Type:[/bold] {p.visa_type}\n"
            f"[bold]Fit:[/bold] {STRENGTH_STYLE[p.strength][0]}\n\n"
            f"[bold]Evidence:[/bold]\n{evidence_lines}\n\n"
            f"[bold]Notes:[/bold] {p.notes}"
        )
        console.print(
            Panel(
                body,
                title=f"{p.country} ({p.country_code})",
                title_align="left",
                border_style="bright_cyan",
            )
        )
    console.print()


def _print_us_context() -> None:
    codes = ", ".join(sorted(c for c in COUNTRY_NAMES if c != "us"))
    console.print(
        Panel(
            "Visa and work-authorization policies change; verify current official requirements.\n\n"
            f"Evaluate parallel pathways with [bold]--country[/bold]: {codes}",
            title="US Visa Climate",
            border_style="yellow",
        )
    )


def _print_visa_availability(report: EvaluationReport) -> None:
    console.print(Panel(
        Text(visa_availability(report.country_of_birth)),
        title="US Visa Availability (not a filing-readiness determination)",
        border_style="yellow",
    ))


def _prepare_llm_markdown(text: str) -> Markdown:
    """Normalize LLM markdown for terminal rendering."""
    cleaned = (
        text.replace("<br>", "\n")
        .replace("<br/>", "\n")
        .replace("<br />", "\n")
    )
    return Markdown(cleaned)


def _print_llm_review(analysis: str, label: str, provider: str) -> None:
    console.print()
    console.rule(f"[bold bright_magenta]LLM Review — {label} ({provider})[/bold bright_magenta]")
    console.print(_prepare_llm_markdown(analysis))
    console.print()


def _print_report(report: EvaluationReport, country: str | None = None) -> None:
    title = "Visa Eligibility Evaluation"
    if country:
        title = f"{COUNTRY_NAMES[country]} — Visa Eligibility"

    console.print(
        Panel(
            f"[bold]{report.name}[/bold]  |  Nationality: {report.nationality}",
            title=title,
            border_style="bright_blue",
        )
    )

    show_us = country in (None, "us")
    show_intl_overview = country is None
    show_intl_country = country is not None and country != "us"

    if show_us:
        _print_summary(report)
        _print_eb1a(report)
        _print_eb1b(report)
        _print_niw(report)
        _print_o1a(report)
        if country is None:
            _print_us_context()

    if show_intl_overview:
        _print_intl_overview(report)
    elif show_intl_country:
        _print_intl_country(report, country)

    if show_us:
        _print_visa_availability(report)



@click.command()
@common_options
@click.option("-c", "--country", default=None, metavar="CODE",
              help="Show only this country (us, au, fr, ae/dubai, ...). Omit for all.")
def main(profile: str, country: str | None, review: bool, provider: str, model: str | None) -> None:
    """Evaluate visa eligibility (US EB-1A/EB-1B/NIW/O-1A + international alternatives)."""
    try:
        country_code = resolve_country(country) if country else None
        data = load_profile(Path(profile))
        report = evaluate(data, country=country_code)
    except (ValueError, OSError) as exc:
        raise click.ClickException(str(exc)) from exc
    _print_report(report, country=country_code)

    if review:
        from .llm_review import llm_review

        label = COUNTRY_NAMES.get(country_code, "all countries") if country_code else "all countries"
        try:
            with console.status(f"[bold cyan]Requesting LLM review ({provider}, {label})..."):
                analysis = llm_review(report, data, provider=provider, model=model, country=country_code)
        except ValueError as exc:
            raise click.ClickException(str(exc)) from exc
        _print_llm_review(analysis, label, provider)
    else:
        console.print("\n  [dim]Run with --review for LLM-powered analysis and action plan.[/dim]\n")


if __name__ == "__main__":
    main()
