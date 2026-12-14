"""Orquesta las reglas y calcula el veredicto y el resumen."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from guardian.models import AnalysisInput, Finding, Severity
from guardian.rules import RULES
from guardian.rules.base import RuleContext

COST_BASIS = "static table, reference list prices"
DEFAULT_MONTHLY_THRESHOLD_USD = 20


@dataclass(frozen=True)
class AnalysisResult:
    findings: list[Finding]
    summary: dict[str, Any]
    verdict: str  # block | warn | ok


def compute_verdict(findings: list[Finding]) -> str:
    severities = {f.severity for f in findings}
    if Severity.CRITICAL in severities:
        return "block"
    if Severity.HIGH in severities or Severity.MEDIUM in severities:
        return "warn"
    return "ok"


def analyze(data: AnalysisInput, monthly_threshold_usd: float = DEFAULT_MONTHLY_THRESHOLD_USD) -> AnalysisResult:
    ctx = RuleContext()
    findings: list[Finding] = []
    for rule in RULES:
        findings += rule.evaluate(data, ctx)
    findings.sort(key=lambda f: (f.severity.rank, f.rule_id, f.logical_id))
    return AnalysisResult(findings, _summary(findings, ctx, monthly_threshold_usd), compute_verdict(findings))


def _summary(findings: list[Finding], ctx: RuleContext, threshold: float) -> dict[str, Any]:
    counts = {severity.value: 0 for severity in Severity}
    for item in findings:
        counts[item.severity.value] += 1

    priced = [f for f in findings if f.rule_id == "GD-004" and f.estimated_monthly_usd is not None]
    minimum = sum(f.estimated_monthly_usd for f in priced)
    maximum = sum(f.evidence.get("max_monthly_usd", f.estimated_monthly_usd) for f in priced)
    unpriced = sum(1 for f in findings if f.rule_id == "GD-004" and f.estimated_monthly_usd is None)

    return {
        **counts,
        "unverifiable_values": ctx.unverifiable,
        "estimated_fixed_monthly_usd": {"min": _number(minimum), "max": _number(maximum), "basis": COST_BASIS},
        "cost_not_estimated": unpriced,
        # The threshold only drives a warning line in the report; it does not change severity.
        "monthly_threshold": {"usd": _number(threshold), "exceeded": minimum > threshold},
    }


def _number(value: float) -> int | float:
    return int(value) if float(value).is_integer() else value
