import pytest

from tests.conftest import load_fixture, run, severities


def change(action="Modify", replacement="False", policy=None, resource_type="AWS::RDS::DBInstance"):
    resource_change = {
        "Action": action,
        "LogicalResourceId": "Db",
        "ResourceType": resource_type,
        "Replacement": replacement,
    }
    if policy:
        resource_change["PolicyAction"] = policy
    return {"Changes": [{"Type": "Resource", "ResourceChange": resource_change}]}


def test_rds_replacement_fixture_is_critical():
    result = run(changeset=load_fixture("changesets", "rds_replacement.json"))
    (item,) = result.findings
    assert (item.rule_id, item.severity.value, item.change) == ("GD-005", "critical", "Replace")
    assert item.message_key == "GD-005.replace_delete"
    assert result.verdict == "block"


def test_retain_fixture_is_medium():
    result = run(changeset=load_fixture("changesets", "rds_retain.json"))
    (item,) = result.findings
    assert (item.severity.value, item.change, item.message_key) == ("medium", "Remove", "GD-005.data_kept")


@pytest.mark.parametrize(
    "action, replacement, policy, severity",
    [
        ("Remove", "False", "Delete", "critical"),
        ("Remove", None, None, "critical"),  # missing PolicyAction: assume data is lost
        ("Modify", "True", "ReplaceAndDelete", "critical"),
        ("Modify", "True", None, "critical"),
        ("Remove", "False", "Retain", "medium"),
        ("Remove", "False", "Snapshot", "medium"),
        ("Modify", "True", "ReplaceAndRetain", "medium"),
        ("Modify", "True", "ReplaceAndSnapshot", "medium"),
        ("Modify", "Conditional", "Delete", "high"),
    ],
)
def test_severity_table(action, replacement, policy, severity):
    assert severities(run(changeset=change(action, replacement, policy)), "GD-005") == [severity]


@pytest.mark.parametrize(
    "action, replacement",
    [("Modify", "False"), ("Add", "False"), ("Modify", None)],
)
def test_changes_that_keep_the_resource_are_fine(action, replacement):
    assert run(changeset=change(action, replacement)).findings == []


@pytest.mark.parametrize(
    "resource_type",
    [
        "AWS::RDS::DBCluster",
        "AWS::DynamoDB::Table",
        "AWS::S3::Bucket",
        "AWS::EFS::FileSystem",
        "AWS::Cognito::UserPool",
        "AWS::OpenSearchService::Domain",
        "AWS::ElastiCache::ReplicationGroup",
        "AWS::KMS::Key",
        "AWS::SQS::Queue",
    ],
)
def test_all_stateful_types_are_covered(resource_type):
    result = run(changeset=change("Remove", "False", "Delete", resource_type))
    assert severities(result, "GD-005") == ["critical"]


def test_stateless_resources_are_ignored():
    assert run(changeset=change("Remove", "False", "Delete", "AWS::Lambda::Function")).findings == []


def test_change_is_attached_to_findings_of_other_rules():
    template = {"Resources": {"Db": {"Type": "AWS::RDS::DBInstance", "Properties": {}}}}
    result = run(template, load_fixture("changesets", "rds_replacement.json"))
    by_rule = {f.rule_id: f.change for f in result.findings}
    assert by_rule == {"GD-004": "Replace", "GD-005": "Replace"}
