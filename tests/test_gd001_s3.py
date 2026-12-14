from tests.conftest import ids, load_fixture, run, tpl

PAB_OK = {"BlockPublicAcls": True, "BlockPublicPolicy": True, "IgnorePublicAcls": True, "RestrictPublicBuckets": True}


def bucket(**props):
    return {"Type": "AWS::S3::Bucket", "Properties": props}


def policy(statement):
    return {"Type": "AWS::S3::BucketPolicy", "Properties": {"PolicyDocument": {"Statement": statement}}}


def test_public_fixture_is_critical():
    result = run(load_fixture("templates", "public_s3.json"))
    found = {(f.logical_id, f.message_key) for f in result.findings if f.rule_id == "GD-001"}
    assert found == {
        ("Uploads", "GD-001.public_access_block"),
        ("Uploads", "GD-001.public_acl"),
        ("UploadsPolicy", "GD-001.public_policy"),
    }
    assert {f.severity.value for f in result.findings if f.rule_id == "GD-001"} == {"critical"}


def test_any_single_flag_false_is_enough():
    result = run(tpl(B=bucket(PublicAccessBlockConfiguration={**PAB_OK, "RestrictPublicBuckets": False})))
    (item,) = result.findings
    assert item.evidence["flags"] == "RestrictPublicBuckets"


def test_string_false_counts():
    result = run(tpl(B=bucket(PublicAccessBlockConfiguration={**PAB_OK, "BlockPublicAcls": "false"})))
    assert len(result.findings) == 1


def test_private_bucket_has_no_findings():
    assert run(tpl(B=bucket(PublicAccessBlockConfiguration=PAB_OK, AccessControl="Private"))).findings == []


def test_bucket_without_any_setting_has_no_findings():
    assert run(tpl(B=bucket())).findings == []


def test_public_read_write_acl():
    assert ids(run(tpl(B=bucket(AccessControl="PublicReadWrite"))), "GD-001")[0][2] == "critical"


def test_policy_principal_variants():
    star = {"Effect": "Allow", "Principal": "*", "Action": "s3:GetObject"}
    aws_star = {"Effect": "Allow", "Principal": {"AWS": "*"}, "Action": "s3:GetObject"}
    aws_list = {"Effect": "Allow", "Principal": {"AWS": ["*"]}, "Action": "s3:GetObject"}
    assert len(run(tpl(P=policy([star]))).findings) == 1
    assert len(run(tpl(P=policy([aws_star]))).findings) == 1
    assert len(run(tpl(P=policy([aws_list]))).findings) == 1


def test_policy_with_condition_deny_or_specific_principal_is_fine():
    condition = {"Effect": "Allow", "Principal": "*", "Action": "s3:GetObject", "Condition": {"StringEquals": {}}}
    deny = {"Effect": "Deny", "Principal": "*", "Action": "s3:*"}
    named = {"Effect": "Allow", "Principal": {"AWS": "arn:aws:iam::123456789012:root"}, "Action": "s3:GetObject"}
    assert run(tpl(P=policy([condition, deny, named]))).findings == []


def test_intrinsic_values_are_counted_not_flagged():
    result = run(tpl(B=bucket(AccessControl={"Ref": "Acl"},
                              PublicAccessBlockConfiguration={"BlockPublicAcls": {"Ref": "Flag"}})))
    assert result.findings == []
    assert result.summary["unverifiable_values"] == 2


def test_intrinsic_principal_is_unverifiable():
    result = run(tpl(P=policy([{"Effect": "Allow", "Principal": {"AWS": {"Fn::Sub": "x"}}, "Action": "s3:Get*"}])))
    assert result.findings == []
    assert result.summary["unverifiable_values"] == 1
