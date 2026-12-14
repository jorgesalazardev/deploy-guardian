import json
import os
from pathlib import Path

import pytest

from guardian.analyzer import analyze
from guardian.models import AnalysisInput
from guardian.parsers.cfn_changeset import parse_changeset
from guardian.parsers.cfn_template import parse_template

TESTS = Path(__file__).parent


def load_fixture(kind: str, name: str):
    return json.loads((TESTS / "fixtures" / kind / name).read_text(encoding="utf-8"))


def make_input(template=None, changeset=None) -> AnalysisInput:
    return AnalysisInput(
        resources=parse_template(template) if template is not None else (),
        changes=parse_changeset(changeset) if changeset is not None else (),
    )


def run(template=None, changeset=None, threshold=20):
    return analyze(make_input(template, changeset), threshold)


def tpl(**resources):
    """Build a template: tpl(Name={"Type": ..., "Properties": {...}})."""
    return {"Resources": resources}


def ids(result, rule_id=None):
    return [(f.rule_id, f.logical_id, f.severity.value) for f in result.findings if rule_id in (None, f.rule_id)]


def severities(result, rule_id):
    return [f.severity.value for f in result.findings if f.rule_id == rule_id]


@pytest.fixture
def golden():
    """Compare with tests/golden/<name>; run with UPDATE_GOLDEN=1 to rewrite the files."""

    def check(name: str, actual: str) -> None:
        path = TESTS / "golden" / name
        if os.environ.get("UPDATE_GOLDEN"):
            path.parent.mkdir(exist_ok=True)
            path.write_text(actual, encoding="utf-8")
        assert path.read_text(encoding="utf-8") == actual

    return check
