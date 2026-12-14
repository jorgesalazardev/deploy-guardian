"""GD-001: S3 expuesto."""

from __future__ import annotations

from typing import Any

from guardian.models import AnalysisInput, Finding, Severity, is_intrinsic
from guardian.rules.base import RuleContext, as_list, finding, is_false, statements

RULE_ID = "GD-001"
_PUBLIC_ACCESS_FLAGS = ("BlockPublicAcls", "BlockPublicPolicy", "IgnorePublicAcls", "RestrictPublicBuckets")
_PUBLIC_ACLS = ("PublicRead", "PublicReadWrite")


def evaluate(data: AnalysisInput, ctx: RuleContext) -> list[Finding]:
    findings: list[Finding] = []
    for resource in data.resources:
        if resource.type == "AWS::S3::Bucket":
            findings += _check_bucket(resource, data, ctx)
        elif resource.type == "AWS::S3::BucketPolicy":
            findings += _check_policy(resource, data, ctx)
    return findings


def _check_bucket(resource, data, ctx) -> list[Finding]:
    found: list[Finding] = []

    block = resource.properties.get("PublicAccessBlockConfiguration")
    if is_intrinsic(block):
        ctx.skip()
    elif isinstance(block, dict):
        open_flags = []
        for flag in _PUBLIC_ACCESS_FLAGS:
            value = block.get(flag)
            if is_intrinsic(value):
                ctx.skip()
            elif is_false(value):
                open_flags.append(flag)
        if open_flags:
            found.append(
                finding(
                    RULE_ID,
                    Severity.CRITICAL,
                    resource,
                    data,
                    "GD-001.public_access_block",
                    {"flags": ",".join(open_flags)},
                )
            )

    acl = resource.properties.get("AccessControl")
    if is_intrinsic(acl):
        ctx.skip()
    elif acl in _PUBLIC_ACLS:
        found.append(finding(RULE_ID, Severity.CRITICAL, resource, data, "GD-001.public_acl", {"acl": acl}))
    return found


def _check_policy(resource, data, ctx) -> list[Finding]:
    document = resource.properties.get("PolicyDocument")
    if is_intrinsic(document):
        ctx.skip()
        return []
    for statement in statements(document):
        if statement.get("Effect") != "Allow" or "Condition" in statement:
            continue
        kind = _principal_kind(statement.get("Principal"))
        if kind == "intrinsic":
            ctx.skip()
        elif kind == "public":
            return [finding(RULE_ID, Severity.CRITICAL, resource, data, "GD-001.public_policy")]
    return []


def _principal_kind(principal: Any) -> str:
    if principal == "*":
        return "public"
    if is_intrinsic(principal):
        return "intrinsic"
    if isinstance(principal, dict) and "AWS" in principal:
        values = as_list(principal["AWS"])
        if "*" in values:
            return "public"
        if any(is_intrinsic(value) for value in values):
            return "intrinsic"
    return "other"
