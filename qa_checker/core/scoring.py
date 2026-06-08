from __future__ import annotations

"""Scoring utilities for Publication Readiness.

Keep all scoring rules in one place so severity penalties, status wording, and
summary calculations are easy to audit and update without touching report, CLI,
or Streamlit code.
"""

from collections import Counter
from dataclasses import dataclass
from typing import Iterable, Mapping

from qa_checker.models import Finding

SEVERITY_HIGH = "HIGH"
SEVERITY_MEDIUM = "MEDIUM"
SEVERITY_LOW = "LOW"
SEVERITY_PASS = "PASS"
STATUS_PASS = "PASS"

# Existing v8 scoring policy. Do not change these values unless the QA policy
# changes, because reports and historical scores depend on them.
SEVERITY_PENALTIES: Mapping[str, int] = {
    SEVERITY_HIGH: 20,
    SEVERITY_MEDIUM: 8,
    SEVERITY_LOW: 2,
}


@dataclass(frozen=True)
class FindingSummary:
    high: int
    medium: int
    low: int
    score: int

    def to_dict(self) -> dict[str, int]:
        return {
            SEVERITY_HIGH: self.high,
            SEVERITY_MEDIUM: self.medium,
            SEVERITY_LOW: self.low,
            "score": self.score,
        }


def summarize(findings: Iterable[Finding]) -> FindingSummary:
    """Summarize findings and calculate the publication readiness score."""
    counter = Counter(f.severity for f in findings if f.status != STATUS_PASS)
    penalty = sum(counter.get(severity, 0) * points for severity, points in SEVERITY_PENALTIES.items())
    return FindingSummary(
        high=counter.get(SEVERITY_HIGH, 0),
        medium=counter.get(SEVERITY_MEDIUM, 0),
        low=counter.get(SEVERITY_LOW, 0),
        score=max(0, 100 - penalty),
    )


def summarize_findings(findings: Iterable[Finding]) -> dict[str, int]:
    """Backward-compatible summary format used by older code and tests."""
    return summarize(findings).to_dict()


def publication_status(score: int, high_findings: int) -> str:
    """Return the business status label for a score and high-severity count."""
    if high_findings > 0 or score < 75:
        return "Belum lolos QA - perlu revisi mayor"

    if score < 90:
        return "Belum lolos QA - perlu revisi terbatas"

    if score < 100:
        return "Lolos QA dengan minor edit"

    return "Lolos QA"
