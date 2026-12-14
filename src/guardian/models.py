"""Modelos del dominio. Sin imports de AWS."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from guardian import messages


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"

    @property
    def rank(self) -> int:
        """0 = most severe; used for sorting."""
        return _SEVERITY_RANK[self.value]


_SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}


class InputError(ValueError):
    """Invalid request. Carries the contract error code and HTTP status."""

    def __init__(self, code: str, message: str, http_status: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


@dataclass(frozen=True)
class Resource:
    logical_id: str
    type: str
    properties: Mapping[str, Any] = field(default_factory=dict)
    deletion_policy: str | None = None
    update_replace_policy: str | None = None


@dataclass(frozen=True)
class Change:
    logical_id: str
    type: str
    action: str  # Add | Modify | Remove | Import | Dynamic | SyncWithActual | Unknown
    replacement: str | None  # True | False | Conditional | None
    policy_action: str | None  # Delete | Retain | Snapshot | ReplaceAndDelete | ...


@dataclass(frozen=True)
class AnalysisInput:
    resources: tuple[Resource, ...] = ()
    changes: tuple[Change, ...] = ()

    def change_label(self, logical_id: str) -> str:
        """Change shown in a finding: Add|Modify|Remove|Replace|Unknown."""
        for change in self.changes:
            if change.logical_id == logical_id:
                if change.replacement == "True":
                    return "Replace"
                if change.action in ("Add", "Modify", "Remove"):
                    return change.action
        return "Unknown"


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: Severity
    logical_id: str
    type: str
    change: str
    message_key: str
    evidence: Mapping[str, Any] = field(default_factory=dict)
    estimated_monthly_usd: float | None = None
    params: Mapping[str, str] = field(default_factory=dict)  # trusted message arguments

    def to_dict(self, lang: str = "en") -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "severity": self.severity.value,
            "resource": {"logical_id": self.logical_id, "type": self.type},
            "change": self.change,
            "title": messages.text(lang, self.message_key, "title", self),
            "evidence": dict(self.evidence),
            "estimated_monthly_usd": _number(self.estimated_monthly_usd),
            "fix": messages.text(lang, self.message_key, "fix", self),
        }


def _number(value: float | None) -> int | float | None:
    if value is None:
        return None
    return int(value) if float(value).is_integer() else value


def is_intrinsic(value: Any) -> bool:
    """True if the value is a CloudFormation intrinsic (Ref, Fn::*), so not a literal."""
    if isinstance(value, dict) and len(value) == 1:
        key = next(iter(value))
        return key == "Ref" or key == "Condition" or str(key).startswith("Fn::")
    return False
