# AGENTS.md

Agent-agnostic project instructions for `borderless`.

Assess profile evidence signals for US employment-based immigration categories and international talent/skilled-migration pathways. Structured ratings are not legal eligibility, filing readiness, or approval predictions.

## How to run

```bash
uv sync --extra dev
uv run borderless schema
uv run borderless validate -p profile.example.yaml --json
uv run borderless -p profile.example.yaml --json
uv run borderless -p profile.example.yaml --country uk --country fr --json
uv run borderless pathways --json
uv run borderless -p profile.example.yaml
uv run borderless -p profile.example.yaml --review
uv run borderless --review --provider anthropic
uv run borderless --review --model deepseek/deepseek-v4-flash
uv run borderless-report -p profile.example.yaml -o report.md --review --provider deepseek
```

## Project structure

```text
borderless/
  __init__.py          # package metadata
  criteria.py          # shared Strength and CriterionResult evidence models
  evaluator.py         # scoring engine: maps profile evidence → criteria → strength ratings
  intl_visas.py        # shared signals/scoring rules + declarative pathway metadata
  profile_loader.py    # field validation, metric warnings, degree completion, date bounds
  cli.py               # rich CLI output, --json mode, and schema/validate/pathways subcommands
  cli_options.py       # profile/review/provider/model options shared by both commands
  schema.py            # JSON Schema, annotated YAML template, structured validation, JSON serializer
  markdown_report.py   # borderless-report markdown output
  policy.py            # dated visa availability shared by all report surfaces
  llm_review.py        # OpenRouter/Anthropic/OpenAI/DeepSeek review
docs/
  index.html           # static zero-backend GitHub Pages agent on-ramp & local report.json viewer
SKILL.md               # agent-agnostic local CV-to-evaluation skill instructions
tests/
  test_cli.py
  test_evaluator.py
  test_intl_visas.py
  test_llm_review.py
  test_markdown_report.py
  test_profile_loader.py
profile.example.yaml   # synthetic example profile (personal profile.yaml is gitignored)
pyproject.toml         # package config, deps, console-script entry points
```

## Development instructions

1. Run commands via `uv run` or `.venv/bin/python`.
2. Keep the Python package a CLI tool (`rich` + `click` + `pyyaml`) — no Python GUI components. Static GitHub Pages assets live separately in `docs/`.
3. Console-script entry points: `borderless` → `borderless.cli:main` and `borderless-report` → `borderless.markdown_report:main`.
4. Tests use pytest with 80% minimum coverage: `uv run pytest`.
5. Keep personal profiles (`profile.yaml`), CVs, and exhibits out of this public repository.
6. Merge changes through pull requests — never push directly to `main`.
7. LLM review providers and API keys:
   - **OpenRouter** (default): `OPENROUTER_API_KEY` — model `deepseek/deepseek-v4-flash`
   - **Anthropic**: `ANTHROPIC_API_KEY` — model `claude-sonnet-5`
   - **OpenAI**: `OPENAI_API_KEY` — model `gpt-5.3-chat-latest`
   - **DeepSeek**: `DEEPSEEK_API_KEY` — model `deepseek-v4-flash`

## Architecture decisions

- **Evaluator = evidence extraction + strength scoring only.** No hardcoded gaps/actions text — nuanced analysis is delegated to `--review`.
- **Shared criterion functions.** Awards, membership, press, judging, articles, etc. are implemented once and reused across EB-1A, EB-1B, and O-1A without mutating results.
- **O-1A derives from EB-1A.** Counts unique applicable criteria (1–6, 8, 9); three Moderate+ signals establish only the initial threshold, never final eligibility.
- **International shares one signal extraction.** `_PATHWAYS` holds names/types/requirements; `_pathway_strength()` centralizes rule families.
- **Provider credentials are isolated.** Missing/blank keys for the selected provider are rejected before client construction; OpenRouter/DeepSeek never fall back to `OPENAI_API_KEY`.
- **Review requests disable default thinking.** OpenRouter sends `extra_body={"reasoning": {"enabled": False}}`; DeepSeek sends `extra_body={"thinking": {"type": "disabled"}}`; Anthropic sends `thinking={"type": "disabled"}`. Reasoning-only or whitespace-only replies stay errors.
- **Completion and experience are conservative.** `completed_education()` excludes expected/in-progress/future degrees; EB-1B experience merges intervals, counts completed months only, and requires completed advanced-degree linkage plus supporting documents for graduate roles ([8 CFR 204.5(i)(3)(ii)](https://www.law.cornell.edu/cfr/text/8/204.5)).
- **Profile input is validated, not silently repaired.** Invalid types/dates report field paths; unknown keys and metric mismatches emit warnings.
- **US visa availability is separate and dated.** `borderless/policy.py` holds the dated snapshot; chargeability follows `country_of_birth`, never nationality.
- **Releases publish via PyPI Trusted Publishing (OIDC).** `.github/workflows/publish.yml` runs tests, checks release tag vs `pyproject.toml`, verifies distributions exclude private files, and publishes via `environment: pypi`.
