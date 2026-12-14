"""Utilidades comunes de las reglas."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from typing import Any, Protocol

from guardian.models import AnalysisInput, Finding, Resource, Severity


class RuleContext:
    """Counts values a rule could not verify (non-literal intrinsics)."""

    def __init__(self) -> None:
        self.unverifiable = 0

    def skip(self, count: int = 1) -> None:
        self.unverifiable += count


class Rule(Protocol):
    RULE_ID: str

    def evaluate(self, data: AnalysisInput, ctx: RuleContext) -> list[Finding]: ...


def as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return list(value) if isinstance(value, (list, tuple)) else [value]


def is_true(value: Any) -> bool:
    return value is True or (isinstance(value, str) and value.lower() == "true")


def is_false(value: Any) -> bool:
    return value is False or (isinstance(value, str) and value.lower() == "false")


def statements(policy_document: Any) -> Iterator[Mapping[str, Any]]:
    """Statements of a policy document (dict or list); non-dict documents give nothing."""
    if not isinstance(policy_document, Mapping):
        return
    for statement in as_list(policy_document.get("Statement")):
        if isinstance(statement, Mapping):
            yield statement


def finding(
    rule_id: str,
    severity: Severity,
    resource: Resource,
    data: AnalysisInput,
    message_key: str,
    evidence: Mapping[str, Any] | None = None,
    estimated: float | None = None,
    params: Mapping[str, str] | None = None,
) -> Finding:
    return Finding(
        rule_id=rule_id,
        severity=severity,
        logical_id=resource.logical_id,
        type=resource.type,
        change=data.change_label(resource.logical_id),
        message_key=message_key,
        evidence=dict(evidence or {}),
        estimated_monthly_usd=estimated,
        params=dict(params or {}),
    )


def literals(values: Iterable[Any], ctx: RuleContext) -> list[str]:
    """Keep string values; count the intrinsics as unverifiable."""
    kept: list[str] = []
    for value in values:
        if isinstance(value, str):
            kept.append(value)
        else:
            ctx.skip()
    return kept
