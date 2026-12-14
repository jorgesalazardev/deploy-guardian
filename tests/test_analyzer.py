from guardian.analyzer import compute_verdict
from guardian.models import Finding, Severity
from tests.conftest import load_fixture, run


def finding(severity):
    return Finding("GD-X", severity, "A", "AWS::S3::Bucket", "Unknown", "GD-001.public_acl")


def test_verdict_rules():
    assert compute_verdict([]) == "ok"
    assert compute_verdict([finding(Severity.LOW)]) == "ok"
    assert compute_verdict([finding(Severity.MEDIUM)]) == "warn"
    assert compute_verdict([finding(Severity.HIGH), finding(Severity.LOW)]) == "warn"
    assert compute_verdict([finding(Severity.LOW), finding(Severity.CRITICAL)]) == "block"


def test_clean_fixture_has_no_findings():
    result = run(load_fixture("templates", "clean.json"))
    assert result.findings == []
    assert result.verdict == "ok"
    assert result.summary["unverifiable_values"] == 1  # the Fn::GetAtt resource in the policy


def test_risky_stack_summary_and_order():
    result = run(load_fixture("templates", "risky_stack.json"), load_fixture("changesets", "rds_replacement.json"))
    assert result.verdict == "block"
    assert [(f.rule_id, f.logical_id) for f in result.findings] == [
        ("GD-001", "Uploads"),
        ("GD-002", "WebSg"),
        ("GD-005", "Db"),
        ("GD-004", "NatGw"),
        ("GD-004", "Db"),
    ]
    summary = result.summary
    assert (summary["critical"], summary["high"], summary["medium"], summary["low"]) == (3, 1, 1, 0)
    assert summary["estimated_fixed_monthly_usd"]["min"] == 45
    assert summary["monthly_threshold"]["exceeded"] is True


def test_findings_serialize_to_the_contract():
    result = run(load_fixture("templates", "nat_gateway.json"))
    data = result.findings[0].to_dict("en")
    assert set(data) == {
        "rule_id",
        "severity",
        "resource",
        "change",
        "title",
        "evidence",
        "estimated_monthly_usd",
        "fix",
    }
    assert data["title"] == "NAT Gateway: charges 24 hours a day"
    assert data["resource"] == {"logical_id": "NatGw", "type": "AWS::EC2::NatGateway"}
    assert result.findings[0].to_dict("es")["title"] == "NAT Gateway: cobra las 24 horas"
