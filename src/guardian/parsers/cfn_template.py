"""Parser de la plantilla de CloudFormation (JSON, como la que genera cdk synth)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from guardian.models import InputError, Resource


def parse_template(data: Any) -> tuple[Resource, ...]:
    """Turn a CloudFormation template (already decoded JSON) into resources."""
    if not isinstance(data, Mapping) or not isinstance(data.get("Resources"), Mapping):
        raise InputError("missing_inputs", "The template must contain a Resources object")

    resources: list[Resource] = []
    for logical_id, body in data["Resources"].items():
        if not isinstance(body, Mapping) or not isinstance(body.get("Type"), str):
            continue
        properties = body.get("Properties")
        resources.append(
            Resource(
                logical_id=str(logical_id),
                type=body["Type"],
                properties=properties if isinstance(properties, Mapping) else {},
                deletion_policy=_as_text(body.get("DeletionPolicy")),
                update_replace_policy=_as_text(body.get("UpdateReplacePolicy")),
            )
        )
    return tuple(resources)


def _as_text(value: Any) -> str | None:
    return value if isinstance(value, str) else None
