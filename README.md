# borderless

[![PyPI](https://img.shields.io/pypi/v/borderless)](https://pypi.org/project/borderless/)
[![Python](https://img.shields.io/pypi/pyversions/borderless)](https://pypi.org/project/borderless/)
[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-blue.svg)](LICENSE)

A CLI that scores candidate profile evidence across US employment-based immigration categories (**EB-1A**, **EB-1B**, **EB2-NIW**, **O-1A**) and **15 international destinations (18 skilled-migration / talent pathways)**.

> **Disclaimer:** Ratings are directional evidence signals — **not filing readiness, legal eligibility, or approval predictions**. Final merits, international recognition, petition requirements, and country-specific rules require separate legal review. Optional `--review` output provides strategic context, not legal advice.

---

## Install & Quick Start

Requires Python 3.11+.

```bash
# Run directly with uvx
uvx borderless -p profile.example.yaml

# Or install from PyPI
pip install borderless
```

For local development:

```bash
git clone https://github.com/deven367/borderless.git
cd borderless
uv sync --extra dev

cp profile.example.yaml profile.yaml          # edit with your own evidence (gitignored)
uv run borderless -p profile.yaml             # US + all international pathways
uv run borderless --country us                # US only
uv run borderless --country fr                # single country (aliases like dubai -> ae work)
```

### Install the agent skill

From the folder where you start your agent, run the matching command to download the released skill into that workspace.

```bash
# Codex
curl -fsSL --create-dirs -o .agents/skills/borderless/SKILL.md https://raw.githubusercontent.com/deven367/borderless/v0.3.0/SKILL.md

# Claude Code
curl -fsSL --create-dirs -o .claude/skills/borderless/SKILL.md https://raw.githubusercontent.com/deven367/borderless/v0.3.0/SKILL.md
```

Open your agent in that folder and ask it to evaluate your visa options from your CV. The skill runs Borderless through `uvx`.

### Agent-First CLI & Static On-Ramp

`borderless` is designed to be driven directly by coding agents (Claude Code, Codex, Cursor, T3 Code) on your local CV and notes. The CLI runs locally with no `borderless` backend; any cloud agent or `--review` provider you choose will receive the profile data you share with it:

```bash
# Inspect exact profile.yaml JSON Schema (or annotated YAML template)
uvx borderless schema
uvx borderless schema --format yaml > profile.yaml

# Validate profile.yaml and capture errors/warnings as JSON
uvx borderless validate -p profile.yaml --json

# Evaluate and emit structured JSON (supports repeatable --country)
uvx borderless -p profile.yaml --json
uvx borderless -p profile.yaml --country uk --country de --country fr --json

# List all supported US + international pathways and aliases
uvx borderless pathways --json
```

See [SKILL.md](https://github.com/deven367/borderless/blob/main/SKILL.md) for the drop-in agent workflow, or open the static zero-backend on-ramp & in-browser `report.json` viewer at [stilltrying.io/borderless](https://stilltrying.io/borderless/) (`docs/index.html`).

### Markdown Reports

```bash
borderless-report -p profile.yaml -o report.md
```

---

## LLM Reviews (`--review`)

Local scoring and Markdown reports work with the base install. To use `--review`, install `borderless[review]` and set the selected provider's API key. Review sends the full profile YAML and the evaluation summary to that provider.

```bash
# Install review support for both commands
pip install 'borderless[review]'
borderless -p profile.yaml --review --country fr

# Or run a reviewed Markdown report with uvx
uvx --from 'borderless[review]' borderless-report -p profile.yaml -o report.md --review
```

Both commands accept `--provider` and `--model`. Each provider uses its own API key.

| Provider | Env Var | Default Model |
| --- | --- | --- |
| `openrouter` *(default)* | `OPENROUTER_API_KEY` | `deepseek/deepseek-v4-flash` |
| `anthropic` | `ANTHROPIC_API_KEY` | `claude-sonnet-5` |
| `openai` | `OPENAI_API_KEY` | `gpt-5.3-chat-latest` |
| `deepseek` | `DEEPSEEK_API_KEY` | `deepseek-v4-flash` |

Reviews disable default thinking tokens on OpenRouter (`reasoning.enabled: false`), DeepSeek (`thinking.type: disabled`), and Anthropic (`thinking: disabled`) so reasoning does not exhaust the 4096-token output budget before producing final text (OpenAI requests omit these flags). Reasoning-only or blank responses raise errors rather than returning internal reasoning. Note that `--model` overrides targeting mandatory-reasoning models (e.g., `deepseek-reasoner` or o-series) may reject or ignore the disable flag depending on the provider.

---

## What It Evaluates

### United States

| Category | Type | Self-Petition | Structured Evidence Threshold |
| --- | --- | --- | --- |
| **EB-1A** | Green card | Yes | ≥3 of 10 criteria *(final merits unassessed)* |
| **EB-1B** | Green card | No (employer) | ≥2 of 6 criteria + 3 yrs experience + qualifying U.S. offer *(recognition unassessed)* |
| **EB2-NIW** | Green card | Yes | Completed EB-2 advanced degree + Dhanasar 3-prong signals |
| **O-1A** | Nonimmigrant | No (employer) | ≥3 of 8 applicable criteria *(sustained acclaim / totality unassessed)* |

**Visa availability** is tracked separately in `borderless/policy.py` as a dated Visa Bulletin snapshot (never inferred from nationality — chargeability normally follows `country_of_birth`, and cutoff dates are not wait-time forecasts). Always verify the current [State Department Visa Bulletin](https://travel.state.gov/content/travel/en/legal/visa-law0/visa-bulletin.html) and [USCIS filing-chart selection](https://www.uscis.gov/visabulletininfo).

### International Alternatives

Use `--country <code>` (or aliases such as `dubai`, `britain`, `holland`, `korea`, `usa`) to inspect a single country. Types reflect the **initial grant**, not later settlement:

| Code | Country | Pathway(s) | Initial Grant |
| --- | --- | --- | --- |
| `au` | Australia | [National Innovation (subclass 858)](https://immi.homeaffairs.gov.au/visas/getting-a-visa/visa-listing/national-innovation-visa-858) | Permanent *(EOI invitation + Form 1000 required)* |
| `nz` | New Zealand | Skilled Migrant / Green List | Permanent |
| `uk` | United Kingdom | Global Talent Visa | Temporary *(endorsement required)* |
| `ca` | Canada | Express Entry / Global Talent Stream | Permanent / Temporary |
| `de` | Germany | EU Blue Card / Opportunity Card | Temporary / Bridge |
| `nl` | Netherlands | Highly Skilled Migrant / Orientation Year | Temporary / Bridge |
| `fr` | France | Passeport Talent (Chercheur) / EU Blue Card | Temporary |
| `it` | Italy | EU Blue Card / Work Permit | Temporary |
| `gr` | Greece | EU Blue Card / Researcher Permit | Temporary |
| `ae` | UAE | Golden Visa (Scientists/Talents) / Employment | Temporary |
| `sg` | Singapore | Employment Pass / Tech.Pass | Temporary |
| `kr` | South Korea | E-7 Professional / F-2 Points | Temporary |
| `ch` | Switzerland | B Permit (Specialists) / L Permit | Temporary |
| `jp` | Japan | Highly Skilled Professional (HSP) / Engineer | Temporary |
| `mx` | Mexico | Temporary Resident / INM Work Permit | Temporary |

International scoring uses completed degrees and explicitly `peer_reviewed: true` publications; Strong fit is heuristic and does not establish invitation, endorsement, or legal eligibility.

---

## Profile Schema (`profile.yaml`)

See [profile.example.yaml](profile.example.yaml) for a complete template. Profiles are validated on load without silently repairing or overwriting supplied values. Invalid types/dates report field paths; unknown top-level keys and metric mismatches emit warnings.

<details>
<summary><strong>Detailed scoring &amp; validation rules (education, experience, EB-1B offers, NIW waiver, salary, awards, Python API)</strong></summary>

- **Degree completion:** `education.status` accepts `completed`, `expected`, or `in_progress`. Future years never count as completed; past years imply completion unless marked `expected`/`in_progress`; current-year or undated entries require `status: completed`. Degrees never add automatic research years.
- **EB-1B research/teaching experience (`work_experience`):** `start`/`end` accept `YYYY`, `YYYY-MM`, `YYYY-MM-DD`, or `end: present`. Completed qualifying months are capped at today, overlapping intervals are merged, and coarse dates use conservative bounds. Graduate roles require an `education_id` linked to a **completed advanced degree** plus `graduate_experience_evidence` (document references for outstanding research or full-responsibility teaching — [8 CFR 204.5(i)(3)(ii)](https://www.law.cornell.edu/cfr/text/8/204.5)). Set `graduate_experience: true/false` to override title-based detection.
- **EB-1B job offer (`eb1b_job_offer`):** Requires `employer`, `country: US`, `position_type` (`tenured`, `tenure_track`, `permanent_research`), `employer_type` (`university`, `higher_education`, `private_research`), and `offer_letter`. Private research employers also need `full_time_researchers >= 3` and `research_accomplishments`. Government research agencies do not automatically qualify ([USCIS Policy Manual Vol. 6, Part F, Ch. 3](https://www.uscis.gov/policy-manual/volume-6-part-f-chapter-3#S-C)).
- **EB-2 base & NIW waiver (`niw_waiver`):** The structured EB-2 base check verifies completed advanced degrees only (bachelor's + 5 years progressive experience or exceptional ability remain separately unassessed). NIW Prong 3 requires both `niw_waiver.argument` and `niw_waiver.evidence` for a `Moderate` signal; otherwise it stays `Weak`.
- **Comparative salary (`salary`):** Requires `amount` plus `percentile` (0–100), `comparison_source`, `comparison_field`, and `comparison_location` (heuristic: `≥95` Strong, `≥90` Moderate, lower/incomplete Weak). Raw salary alone never establishes the criterion.
- **Leading/critical role:** Requires a listed `leading_roles` entry (unless `critical_role: false`) or a `work_experience` entry with `critical_role: true`, paired with `distinguished: true`; employer reputation alone is insufficient.
- **Awards & hackathons:** Combines `awards` and `hackathons` (2+ national/international → Strong; 1 national/international or 2+ other → Moderate). Scope counts can inflate hackathon placements and do **not** establish a recognized prize for excellence without documentary review.
- **Metric coverage:** `metrics` are source aggregates and are never overwritten when they differ from the listed `publications`; discrepancies surface as warnings.
- **Python API:** `EvaluationReport` exposes `eb1a_threshold_met`, `eb1b_prerequisites_met`, and `niw_signals_supported`.

</details>

---

## Development & Tests

```bash
uv sync --extra dev
uv run pytest
```

## License

[MIT + NO CLAUDE License (`MITNC-1.0`)](LICENSE) (`LicenseRef-MITNC-1.0`) — permissive MIT-style terms for everyone except Anthropic, PBC.
