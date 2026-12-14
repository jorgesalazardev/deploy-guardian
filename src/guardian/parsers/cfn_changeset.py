"""Parser del JSON de describe-change-set. Los valores se limitan a conjuntos conocidos."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from guardian.models import Change, InputError

_ACTIONS = {"Add", "Modify", "Remove", "Import", "Dynamic", "SyncWithActual"}
_REPLACEMENTS = {"True", "False", "Conditional"}
_POLICY_ACTIONS = {
    "Delete",
    "Retain",
    "Snapshot",
    "ReplaceAndDelete",
    "ReplaceAndRetain",
    "ReplaceAndSnapshot",
    "RetainExceptOnCreate",
}


def parse_changeset(data: Any) -> tuple[Change, ...]:
    """Turn a describe-change-set document into changes."""
    entries = data.get("Changes") if isinstance(data, Mapping) else data
    if not isinstance(entries, list):
        raise InputError("missing_inputs", "The change set must contain a Changes list")

    changes: list[Change] = []
    for entry in entries:
        if not isinstance(entry, Mapping):
            continue
        change = entry.get("ResourceChange")
        if not isinstance(change, Mapping):
            continue
        logical_id = change.get("LogicalResourceId")
        resource_type = change.get("ResourceType")
        if not isinstance(logical_id, str) or not isinstance(resource_type, str):
            continue
        changes.append(
            Change(
                logical_id=logical_id,
                type=resource_type,
                action=_known(change.get("Action"), _ACTIONS) or "Unknown",
                replacement=_known(change.get("Replacement"), _REPLACEMENTS),
                policy_action=_known(change.get("PolicyAction"), _POLICY_ACTIONS),
            )
        )
    return tuple(changes)


def _known(value: Any, allowed: set[str]) -> str | None:
    return value if isinstance(value, str) and value in allowed else None
