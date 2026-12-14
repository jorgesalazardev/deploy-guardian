"""GD-003: IAM con comodines."""

from __future__ import annotations

from guardian.models import AnalysisInput, Finding, Severity, is_intrinsic
from guardian.rules.base import RuleContext, as_list, finding, literals, statements

RULE_ID = "GD-003"
_SERVICE_WILDCARDS = ("iam:*", "sts:*", "organizations:*")


def evaluate(data: AnalysisInput, ctx: RuleContext) -> list[Finding]:
    findings: list[Finding] = []
    for resource in data.resources:
        for document in _documents(resource, ctx):
            for statement in statements(document):
                result = _check_statement(resource, statement, data, ctx)
                if result is not None:
                    findings.append(result)
    return findings


def _documents(resource, ctx) -> list:
    props = resource.properties
    if resource.type in ("AWS::IAM::Policy", "AWS::IAM::ManagedPolicy"):
        documents = [props.get("PolicyDocument")]
    elif resource.type == "AWS::IAM::Role":
        policies = props.get("Policies")
        if is_intrinsic(policies):
            ctx.skip()
            return []
        documents = [p.get("PolicyDocument") for p in as_list(policies) if isinstance(p, dict)]
    else:
        return []
    kept = []
    for document in documents:
        if is_intrinsic(document):
            ctx.skip()
        elif document is not None:
            kept.append(document)
    return kept


def _check_statement(resource, statement, data, ctx) -> Finding | None:
    effect = statement.get("Effect")
    if is_intrinsic(effect):
        ctx.skip()
        return None
    if effect != "Allow":
        return None

    actions = [a.lower() for a in literals(as_list(statement.get("Action")), ctx)]
    resources = literals(as_list(statement.get("Resource")), ctx)
    all_resources = "*" in resources

    if "*" in actions and all_resources:
        return finding(RULE_ID, Severity.CRITICAL, resource, data, "GD-003.full_wildcard")
    if "*" in actions:
        return finding(RULE_ID, Severity.HIGH, resource, data, "GD-003.action_wildcard")
    if all_resources:
        for wildcard in _SERVICE_WILDCARDS:
            if wildcard in actions:
                return finding(RULE_ID, Severity.HIGH, resource, data, "GD-003.service_wildcard",
                               {"action": wildcard})
    return None
