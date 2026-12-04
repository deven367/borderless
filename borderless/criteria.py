"""USCIS visa criteria definitions for green-card eligibility evaluation.

Sources:
- EB1A: 8 CFR 204.5(h)(3), USCIS Policy Manual Vol 6, Part F, Ch 2
  (updated Oct 2024)
- EB1B: 8 CFR 204.5(i), USCIS Policy Manual Vol 6, Part F, Ch 3
  (updated Sep 2023)
- EB2-NIW: Matter of Dhanasar, 26 I&N Dec. 884 (AAO 2016),
  USCIS Policy Manual Vol 6, Part F, Ch 5 (updated Jan 2025)
- O-1A: 8 CFR 214.2(o), USCIS Policy Manual Vol 2, Part M, Ch 4
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Strength(Enum):
    NOT_MET = "not_met"
    WEAK = "weak"
    MODERATE = "moderate"
    STRONG = "strong"


@dataclass
class CriterionResult:
    """Evaluation result for a single criterion."""

    criterion_id: str
    name: str
    strength: Strength
    evidence: list[str] = field(default_factory=list)
