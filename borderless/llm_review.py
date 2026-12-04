"""LLM-powered review of the evaluation report.

Sends the structured evaluation to an external LLM (OpenRouter, Anthropic, or OpenAI)
for a nuanced, immigration-attorney-style analysis.
"""

from __future__ import annotations

import os

import yaml

from .evaluator import EvaluationReport
from .intl_visas import COUNTRY_NAMES
from .policy import visa_availability

PROVIDERS = ("openrouter", "anthropic", "openai", "deepseek")
_MISSING_REVIEW_EXTRA = (
    "Install review dependencies with pip install 'borderless[review]' "
    "or pass --from 'borderless[review]' to uvx."
)

SYSTEM_PROMPT = """\
You are an experienced immigration strategist specializing in global talent mobility \
for researchers and technologists. You have deep knowledge of:

- **US**: EB-1A, EB-1B, EB2-NIW, O-1A (USCIS policy, Kazarian two-step analysis)
- **International alternatives**: Australia National Innovation (858), UK Global Talent, \
Canada Express Entry/GTS, Germany EU Blue Card/Chancenkarte, Netherlands HSM, \
New Zealand Skilled Migrant/Green List, Singapore EP/Tech.Pass, South Korea E-7

Given a candidate's profile and structured evaluation report, provide:

1. **Overall assessment** – a candid 2-3 sentence verdict on filing readiness.
2. **US strategy** – strongest arguments, critical weaknesses, and filing timeline \
for EB-1A / EB-1B / NIW / O-1A. Reference USCIS criteria by name.
3. **International alternatives** – given increasing US student/work visa uncertainty, \
rank the top 3 non-US destinations for this profile. For each, name the specific \
visa pathway, assess likelihood, and note key requirements (endorsement, job offer, \
points threshold). Cover at least Europe, Australia/NZ, and East Asia where relevant.
4. **Strategic recommendations** – 3-5 concrete, prioritized actions across US and \
international options, with estimated timelines.
5. **Recommended path** – single best overall strategy considering US difficulty, \
India backlog (if applicable), and international mobility.

Be specific and honest about weaknesses. Distinguish petition eligibility, adjustment \
filing availability, and final action. Use the source-dated availability snapshot in \
the report, never infer chargeability from nationality or predict waits from cutoff \
dates. Verify current sources before advising. Keep the response concise and actionable.
"""


def _report_to_text(report: EvaluationReport, profile: dict) -> str:
    """Serialize the evaluation report into a text summary for the LLM."""
    lines = [
        f"# Candidate: {report.name}",
        f"Nationality: {report.nationality}",
        f"Field: {profile.get('field', 'N/A')}",
        visa_availability(report.country_of_birth),
        "",
        f"## EB-1A (need 3/10): {report.eb1a_met_count} met, {report.eb1a_strong_count} strong",
        "These are heuristic initial evidence signals, not a final-merits or approval determination.",
    ]

    for r in report.eb1a_results:
        evidence = "; ".join(r.evidence) if r.evidence else "none"
        lines.append(f"  - {r.name}: {r.strength.value} | Evidence: {evidence}")

    lines.append("")
    lines.append(f"## EB-1B (need 2/6 + employer): {report.eb1b_met_count} criteria met")
    for r in report.eb1b_results:
        evidence = "; ".join(r.evidence) if r.evidence else "none"
        lines.append(f"  - {r.name}: {r.strength.value} | Evidence: {evidence}")

    lines.append("")
    lines.append(f"## EB2-NIW Dhanasar: {'prong signals present' if report.niw_prongs_met else 'gaps remain'}")
    lines.append(f"Overall NIW qualification and prongs supported: {report.niw_signals_supported}; attorney review required")
    for r in report.niw_results:
        evidence = "; ".join(r.evidence) if r.evidence else "none"
        lines.append(f"  - {r.name}: {r.strength.value} | Evidence: {evidence}")

    if report.eb2_base:
        lines.append(f"  - EB-2 base qualification: {report.eb2_base.strength.value}")

    if report.o1a_result:
        lines.append("")
        lines.append(f"## O-1A initial threshold signals (totality unassessed): {report.o1a_result.strength.value}")
        for e in report.o1a_result.evidence:
            lines.append(f"  - {e}")

    if report.intl_results:
        lines.append("")
        lines.append("## International pathways (heuristic)")
        for p in report.intl_results:
            evidence = "; ".join(p.evidence) if p.evidence else "none"
            lines.append(
                f"  - {p.country} / {p.pathway} ({p.visa_type}): "
                f"{p.strength.value} | {evidence}"
            )
            if p.notes:
                lines.append(f"    Note: {p.notes}")

    lines.append("")
    lines.append("## Profile YAML")
    lines.append(yaml.dump(profile, default_flow_style=False, sort_keys=False))

    return "\n".join(lines)


def _require_api_key(env_var: str) -> str:
    api_key = os.environ.get(env_var)
    if not api_key or not api_key.strip():
        raise ValueError(f"Set {env_var} before requesting an LLM review")
    return api_key


def _call_openai_compatible(
    user_message: str,
    model: str,
    base_url: str | None = None,
    api_key_env: str = "OPENAI_API_KEY",
    extra_body: dict | None = None,
) -> str:
    """Call any OpenAI-compatible chat API.

    Args:
        user_message: The profile report text to review.
        model: Model name.
        base_url: Custom base URL (e.g. OpenRouter). None uses OpenAI default.
        api_key_env: Env var name for the API key.
        extra_body: Provider-specific request options, such as disabling thinking.
    """
    try:
        from openai import OpenAI
    except ModuleNotFoundError as exc:
        if exc.name != "openai":
            raise
        raise ValueError(_MISSING_REVIEW_EXTRA) from exc

    client_kwargs: dict = {"api_key": _require_api_key(api_key_env)}
    if base_url is not None:
        client_kwargs["base_url"] = base_url

    client = OpenAI(**client_kwargs)
    response = client.chat.completions.create(
        model=model,
        max_tokens=4096,
        extra_body=extra_body,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_message},
        ],
    )
    content = response.choices[0].message.content
    if not (content or "").strip():
        raise ValueError(
            f"OpenAI-compatible response ({base_url or 'OpenAI'}) contained no content"
        )
    return content


def _call_anthropic(user_message: str, model: str) -> str:
    try:
        from anthropic import Anthropic
    except ModuleNotFoundError as exc:
        if exc.name != "anthropic":
            raise
        raise ValueError(_MISSING_REVIEW_EXTRA) from exc

    client = Anthropic(api_key=_require_api_key("ANTHROPIC_API_KEY"))
    response = client.messages.create(
        model=model,
        max_tokens=4096,
        thinking={"type": "disabled"},
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )
    text_parts = [block.text for block in response.content if block.type == "text"]
    if not text_parts:
        raise ValueError("Anthropic response contained no text blocks")
    return "\n".join(text_parts)


DEFAULT_MODELS = {
    "openrouter": "deepseek/deepseek-v4-flash",
    "anthropic": "claude-sonnet-5",
    "openai": "gpt-5.3-chat-latest",
    "deepseek": "deepseek-v4-flash",
}


def llm_review(
    report: EvaluationReport,
    profile: dict,
    provider: str = "openrouter",
    model: str | None = None,
    country: str | None = None,
) -> str:
    """Send the evaluation report to an LLM and return its analysis.

    Args:
        report: The structured evaluation report.
        profile: The raw profile dict from YAML.
        provider: "openrouter", "anthropic", "openai", or "deepseek".
        model: Model name override. Defaults to provider-specific default.
        country: Optional country code to focus the review (e.g. "fr", "us").

    Returns:
        The LLM's analysis as a string.
    """
    if provider not in PROVIDERS:
        raise ValueError(f"Unknown provider {provider!r}. Choose from {PROVIDERS}")

    model = model or DEFAULT_MODELS[provider]
    focus = ""
    if country:
        name = COUNTRY_NAMES.get(country, country)
        focus = f"Focus your analysis on {name} visa pathways only.\n\n"

    user_message = (
        focus
        + "Review this visa eligibility evaluation and provide your analysis:\n\n"
        + _report_to_text(report, profile)
    )

    if provider == "anthropic":
        return _call_anthropic(user_message, model)
    if provider == "openrouter":
        return _call_openai_compatible(
            user_message,
            model,
            base_url="https://openrouter.ai/api/v1",
            api_key_env="OPENROUTER_API_KEY",
            extra_body={"reasoning": {"enabled": False}},
        )
    if provider == "deepseek":
        return _call_openai_compatible(
            user_message,
            model,
            base_url="https://api.deepseek.com",
            api_key_env="DEEPSEEK_API_KEY",
            extra_body={"thinking": {"type": "disabled"}},
        )
    return _call_openai_compatible(user_message, model)
