"""Source-dated visa availability, separate from evidence scoring."""

from datetime import date

POLICY_AS_OF = date(2026, 10, 1)
BULLETIN_SOURCE = "https://adoptions.state.gov/content/dam/visas/Bulletins/visabulletin_October2026.pdf"
FILING_SOURCE = "https://www.uscis.gov/visabulletininfo"
# Final action and adjustment filing are different gates, not wait-time estimates.
INDIA_CUTOFFS = {
    "EB-1": ("2023-02-01", "2024-07-01"),
    "EB-2": ("2013-11-01", "2015-01-15"),
}


def visa_availability(country_of_birth: str | None) -> str:
    lines = [f"US visa availability snapshot: {POLICY_AS_OF.isoformat()}."]
    if date.today().replace(day=1) > POLICY_AS_OF:
        lines.append("Snapshot is stale: consult the latest monthly bulletin before relying on it.")
    lines.append("Chargeability normally follows country of birth, not nationality; exceptions require assessment.")
    if (country_of_birth or "").strip().casefold() == "india":
        for category, (final_action, filing) in INDIA_CUTOFFS.items():
            lines.append(f"India {category}: final action {final_action}; dates for filing {filing}.")
        lines.append("USCIS selected Dates for Filing for employment-based adjustment in this snapshot month.")
    else:
        lines.append("Chargeability/availability unassessed: consult the bulletin for the applicable birth country and priority date.")
    lines.extend([
        "Petition evidence, adjustment filing, and final visa issuance are separate decisions. Cutoff dates do not predict a new applicant's wait.",
        f"Sources: {BULLETIN_SOURCE} ; {FILING_SOURCE}",
    ])
    return "\n".join(lines)
