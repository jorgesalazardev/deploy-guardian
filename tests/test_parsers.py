import pytest

from guardian.models import InputError
from guardian.parsers.cfn_changeset import parse_changeset
from guardian.parsers.cfn_template import parse_template
from tests.conftest import load_fixture


def test_parse_template_reads_resources_and_policies():
    resources = parse_template(
        {"Resources": {"Db": {"Type": "AWS::RDS::DBInstance", "DeletionPolicy": "Retain", "Properties": {"A": 1}}}}
    )
    assert len(resources) == 1
    assert resources[0].logical_id == "Db"
    assert resources[0].deletion_policy == "Retain"
    assert resources[0].properties == {"A": 1}


@pytest.mark.parametrize("bad", [None, [], {}, {"Resources": []}, "text"])
def test_parse_template_requires_resources_object(bad):
    with pytest.raises(InputError) as error:
        parse_template(bad)
    assert error.value.code == "missing_inputs"


def test_parse_template_skips_malformed_resources():
    resources = parse_template({"Resources": {"A": "x", "B": {"Properties": {}}, "C": {"Type": "AWS::SQS::Queue"}}})
    assert [r.logical_id for r in resources] == ["C"]
    assert resources[0].properties == {}


def test_parse_changeset_fixture():
    (change,) = parse_changeset(load_fixture("changesets", "rds_replacement.json"))
    assert (change.logical_id, change.action, change.replacement, change.policy_action) == (
        "Db",
        "Modify",
        "True",
        "ReplaceAndDelete",
    )


def test_parse_changeset_accepts_a_bare_list_and_ignores_unknown_values():
    (change,) = parse_changeset(
        [
            {
                "ResourceChange": {
                    "Action": "Explode",
                    "LogicalResourceId": "X",
                    "ResourceType": "AWS::SQS::Queue",
                    "Replacement": "Maybe",
                    "PolicyAction": "<script>",
                }
            }
        ]
    )
    assert change.action == "Unknown"
    assert change.replacement is None
    assert change.policy_action is None


def test_parse_changeset_requires_a_changes_list():
    with pytest.raises(InputError):
        parse_changeset({"Changes": "nope"})
