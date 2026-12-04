---
name: borderless
description: Evaluate a candidate's CV, publications, and evidence against US (EB-1A, EB-1B, EB2-NIW, O-1A) and 15 international talent/skilled-migration visa pathways using the local borderless CLI.
---

# borderless — Agent Visa Evidence Evaluation Skill

Use this skill when the user wants to evaluate their immigration or talent-visa options locally from a CV, resume, Google Scholar profile, LinkedIn export, or notes.

> **Important:** `borderless` produces directional evidence signals only — never present its output as legal advice, filing readiness, or approval predictions.

## Workflow

1. **Inspect the schema first** so you map evidence into exact, valid fields on the first try:
   ```bash
   uvx borderless schema
   # Or inspect the annotated YAML starter:
   uvx borderless schema --format yaml
   ```

2. **Gather local evidence** from files the user points to (CV, resume, papers, letters, notes). Do not fabricate metrics, dates, peer-review status, percentiles, or offer details.

3. **Ask concise clarifying questions only for missing high-impact fields** that materially change scoring:
   - `country_of_birth` (for US Visa Bulletin chargeability; never infer from `nationality`)
   - Exact graduation status (`education[].status`: `completed`, `expected`, or `in_progress`)
   - Whether each publication is `peer_reviewed: true` (required for international scoring)
   - Aggregate Google Scholar metrics (`total_citations`, `h_index`, `paper_count`)
   - Peer-review / judging venues, awards scope (`national` / `international`), leading/critical roles, or comparative salary percentile + benchmark source
   - Any qualifying U.S. research/teaching job offer (`eb1b_job_offer`) or NIW Prong 3 waiver rationale (`niw_waiver`)

4. **Write `profile.yaml` locally** (never commit personal `profile.yaml`, CVs, or exhibits to a public git repository) and **validate it in a loop until clean**:
   ```bash
   uvx borderless validate -p profile.yaml --json
   ```
   Fix any reported `errors` and double-check any `warnings` (such as unknown keys or citation-count mismatches).

5. **Run structured evaluation**:
   ```bash
   # All 4 US + 18 international pathways (22 total across 16 destinations)
   uvx borderless -p profile.yaml --json

   # Or filter to one or more destinations (repeatable --country)
   uvx borderless -p profile.yaml --country us --json
   uvx borderless -p profile.yaml --country uk --country de --country fr --json

   # Inspect all supported country codes and aliases
   uvx borderless pathways --json
   ```

6. **Synthesize the results for the user** (you are the strategic reviewer—no separate `--review` API key is required):
   - Highlight the strongest pathways today with the exact evidence signals from the JSON output.
   - Explain clearly what remains unassessed (e.g., EB-1A final merits, O-1A totality, country-specific endorsement/salary/language rules, Visa Bulletin cutoffs).
   - List the highest-leverage evidence gaps and concrete actions over the next 6–12 months.
   - Optionally save `report.json` (`uvx borderless -p profile.yaml --json > report.json`) or `report.md` (`uvx --from borderless borderless-report -p profile.yaml -o report.md`) so the user can view it locally in the static viewer (https://deven367.github.io/borderless/) or share it with an immigration attorney.
