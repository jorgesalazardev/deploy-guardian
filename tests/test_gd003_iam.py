from tests.conftest import load_fixture, run, severities, tpl


def policy(*statements, kind="AWS::IAM::Policy"):
    return {"Type": kind, "Properties": {"PolicyDocument": {"Statement": list(statements)}}}


def allow(action, resource="*"):
    return {"Effect": "Allow", "Action": action, "Resource": resource}


def test_fixture_is_critical():
    result = run(load_fixture("templates", "iam_wildcard.json"))
    assert severities(result, "GD-003") == ["critical"]


def test_action_star_on_all_resources_in_lists():
    assert severities(run(tpl(P=policy(allow(["*"], ["*"])))), "GD-003") == ["critical"]


def test_action_star_on_scoped_resource_is_high():
    result = run(tpl(P=policy(allow("*", "arn:aws:s3:::bucket/*"))))
    assert severities(result, "GD-003") == ["high"]
    assert result.findings[0].message_key == "GD-003.action_wildcard"


def test_service_wildcards_on_star_are_high():
    for action in ("iam:*", "sts:*", "organizations:*", "IAM:*"):
        assert severities(run(tpl(P=policy(allow(action)))), "GD-003") == ["high"]


def test_service_wildcard_on_scoped_resource_is_fine():
    assert run(tpl(P=policy(allow("iam:*", "arn:aws:iam::123456789012:role/x")))).findings == []


def test_specific_actions_on_star_are_fine():
    assert run(tpl(P=policy(allow(["s3:GetObject", "dynamodb:Query"])))).findings == []


def test_deny_is_ignored():
    deny = {"Effect": "Deny", "Action": "*", "Resource": "*"}
    assert run(tpl(P=policy(deny))).findings == []


def test_managed_policy_and_role_inline_policies():
    managed = policy(allow("*"), kind="AWS::IAM::ManagedPolicy")
    role = {
        "Type": "AWS::IAM::Role",
        "Properties": {"Policies": [{"PolicyName": "p", "PolicyDocument": {"Statement": [allow("*")]}}]},
    }
    result = run(tpl(M=managed, R=role))
    assert sorted(f.logical_id for f in result.findings) == ["M", "R"]


def test_intrinsic_action_is_unverifiable():
    result = run(tpl(P=policy(allow({"Fn::Join": ["", ["s3", ":*"]]}))))
    assert result.findings == []
    assert result.summary["unverifiable_values"] == 1


def test_single_statement_dict_is_accepted():
    resource = {"Type": "AWS::IAM::Policy", "Properties": {"PolicyDocument": {"Statement": allow("*")}}}
    assert severities(run(tpl(P=resource)), "GD-003") == ["critical"]
