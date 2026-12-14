"""GD-002: puerto abierto a internet."""

from __future__ import annotations

from typing import Any

from guardian.models import AnalysisInput, Finding, Severity, is_intrinsic
from guardian.rules.base import RuleContext, as_list, finding

RULE_ID = "GD-002"
SENSITIVE_PORTS = (22, 3389, 3306, 5432, 1433, 27017, 6379)
_WEB_PORTS = (80, 443)
_OPEN_CIDRS = ("0.0.0.0/0", "::/0")


def evaluate(data: AnalysisInput, ctx: RuleContext) -> list[Finding]:
    findings: list[Finding] = []
    for resource in data.resources:
        if resource.type == "AWS::EC2::SecurityGroup":
            rules = resource.properties.get("SecurityGroupIngress")
            if is_intrinsic(rules):
                ctx.skip()
                continue
            for rule in as_list(rules):
                findings += _check_rule(resource, rule, data, ctx)
        elif resource.type == "AWS::EC2::SecurityGroupIngress":
            findings += _check_rule(resource, resource.properties, data, ctx)
    return findings


def _check_rule(resource, rule: Any, data, ctx) -> list[Finding]:
    if not isinstance(rule, dict):
        return []
    cidr = _open_cidr(rule, ctx)
    if cidr is None:
        return []

    protocol = rule.get("IpProtocol")
    if is_intrinsic(protocol):
        ctx.skip()
        return []
    protocol = str(protocol).lower()
    if protocol == "-1":
        return [finding(RULE_ID, Severity.CRITICAL, resource, data, "GD-002.all_traffic", {"cidr": cidr})]
    if protocol in ("icmp", "icmpv6", "1", "58"):
        return []  # no port: out of scope for this rule

    ports = _port_range(rule, ctx)
    if ports is None:
        return []
    low, high = ports
    evidence = {
        "ports": str(low) if low == high else f"{low}-{high}",
        "protocol": protocol if protocol in ("tcp", "udp") else "other",
        "cidr": cidr,
    }
    if any(low <= port <= high for port in SENSITIVE_PORTS):
        return [finding(RULE_ID, Severity.CRITICAL, resource, data, "GD-002.open_port", evidence)]
    if low == high and low in _WEB_PORTS:
        return []
    return [finding(RULE_ID, Severity.HIGH, resource, data, "GD-002.open_port", evidence)]


def _open_cidr(rule: dict, ctx) -> str | None:
    for key in ("CidrIp", "CidrIpv6"):
        value = rule.get(key)
        if is_intrinsic(value):
            ctx.skip()
        elif value in _OPEN_CIDRS:
            return value
    return None


def _port_range(rule: dict, ctx) -> tuple[int, int] | None:
    try:
        raw_from, raw_to = rule.get("FromPort"), rule.get("ToPort")
        if is_intrinsic(raw_from) or is_intrinsic(raw_to):
            ctx.skip()
            return None
        low, high = int(raw_from), int(raw_to)
    except (TypeError, ValueError):
        return None
    return (min(low, high), max(low, high))
