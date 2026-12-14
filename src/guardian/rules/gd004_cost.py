"""GD-004: recursos que cobran encendidos (costo fijo mensual de referencia)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from guardian.models import AnalysisInput, Finding, Severity, is_intrinsic
from guardian.rules.base import RuleContext, finding

RULE_ID = "GD-004"
HIGH_ABOVE_USD = 30  # severity bands from the spec: >30 high, 10-30 medium, <10 low
MEDIUM_FROM_USD = 10


@lru_cache(maxsize=1)
def load_cost_table() -> dict[str, Any]:
    path = Path(__file__).resolve().parent.parent / "cost_table.json"
    return json.loads(path.read_text(encoding="utf-8"))


def severity_for(monthly_usd: float | None) -> Severity:
    if monthly_usd is None:
        return Severity.LOW
    if monthly_usd > HIGH_ABOVE_USD:
        return Severity.HIGH
    if monthly_usd >= MEDIUM_FROM_USD:
        return Severity.MEDIUM
    return Severity.LOW


def evaluate(data: AnalysisInput, ctx: RuleContext) -> list[Finding]:
    table = load_cost_table()
    findings: list[Finding] = []
    for resource in data.resources:
        entry = table["resources"].get(resource.type)
        if entry is None or not _applies(resource, ctx):
            continue
        minimum, maximum = entry["min"], entry["max"]
        evidence: dict[str, Any] = {"region": table["region"]}
        if minimum is not None and maximum != minimum:
            evidence["max_monthly_usd"] = maximum
        key = "GD-004.running_cost" if minimum is not None else "GD-004.cost_unknown"
        findings.append(
            finding(
                RULE_ID,
                severity_for(minimum),
                resource,
                data,
                key,
                evidence,
                minimum,
                {"label": entry["label"], "fix_en": entry["fix"]["en"], "fix_es": entry["fix"]["es"]},
            )
        )
    return findings


def _applies(resource, ctx: RuleContext) -> bool:
    """Only interface VPC endpoints and Fargate services are charged by the hour."""
    props = resource.properties
    if resource.type == "AWS::EC2::VPCEndpoint":
        return _literal_equals(props.get("VpcEndpointType"), "Interface", ctx)
    if resource.type == "AWS::ECS::Service":
        return _literal_equals(props.get("LaunchType"), "FARGATE", ctx)
    return True


def _literal_equals(value: Any, expected: str, ctx: RuleContext) -> bool:
    if is_intrinsic(value):
        ctx.skip()
        return False
    return value == expected
