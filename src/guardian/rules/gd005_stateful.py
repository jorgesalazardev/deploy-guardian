"""GD-005: Remove / Replacement de recursos con estado (usa el change set)."""

from __future__ import annotations

from guardian.models import AnalysisInput, Change, Finding, Resource, Severity
from guardian.rules.base import RuleContext

RULE_ID = "GD-005"
STATEFUL_TYPES = frozenset(
    {
        "AWS::RDS::DBInstance",
        "AWS::RDS::DBCluster",
        "AWS::DynamoDB::Table",
        "AWS::S3::Bucket",
        "AWS::EFS::FileSystem",
        "AWS::Cognito::UserPool",
        "AWS::OpenSearchService::Domain",
        "AWS::KMS::Key",
        "AWS::SQS::Queue",
    }
)
_DATA_KEPT = ("Retain", "Snapshot", "ReplaceAndRetain", "ReplaceAndSnapshot", "RetainExceptOnCreate")


def is_stateful(resource_type: str) -> bool:
    return resource_type in STATEFUL_TYPES or resource_type.startswith("AWS::ElastiCache::")


def evaluate(data: AnalysisInput, ctx: RuleContext) -> list[Finding]:
    findings: list[Finding] = []
    for change in data.changes:
        if is_stateful(change.type):
            result = _check_change(change)
            if result is not None:
                findings.append(result)
    return findings


def _check_change(change: Change) -> Finding | None:
    removed = change.action == "Remove"
    replaced = change.replacement == "True"
    evidence = {
        "action": change.action,
        "replacement": change.replacement or "None",
        "policy_action": change.policy_action or "None",
    }
    if removed or replaced:
        label = "Remove" if removed else "Replace"
        if change.policy_action in _DATA_KEPT:
            severity, key = Severity.MEDIUM, "GD-005.data_kept"
        else:  # Delete, ReplaceAndDelete or missing: assume the data is lost
            severity = Severity.CRITICAL
            key = "GD-005.remove_delete" if removed else "GD-005.replace_delete"
    elif change.replacement == "Conditional":
        label, severity, key = "Modify", Severity.HIGH, "GD-005.conditional"
    else:
        return None
    return Finding(
        rule_id=RULE_ID,
        severity=severity,
        logical_id=change.logical_id,
        type=change.type,
        change=label,
        message_key=key,
        evidence=evidence,
    )
