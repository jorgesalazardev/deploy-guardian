import pytest

from guardian.rules.gd004_cost import load_cost_table, severity_for
from tests.conftest import load_fixture, run, tpl


def one(resource_type, **props):
    return {"R": {"Type": resource_type, "Properties": props}}


def test_nat_fixture_is_high_with_cost():
    result = run(load_fixture("templates", "nat_gateway.json"))
    (item,) = [f for f in result.findings if f.rule_id == "GD-004"]
    assert (item.logical_id, item.severity.value, item.estimated_monthly_usd) == ("NatGw", "high", 33)
    assert result.summary["estimated_fixed_monthly_usd"] == {
        "min": 33,
        "max": 33,
        "basis": "static table, reference list prices",
    }


@pytest.mark.parametrize(
    "value, expected",
    [(None, "low"), (0, "low"), (9.99, "low"), (10, "medium"), (30, "medium"), (30.01, "high"), (175, "high")],
)
def test_severity_bands(value, expected):
    assert severity_for(value).value == expected


@pytest.mark.parametrize(
    "resource_type, props, severity, cost",
    [
        ("AWS::ElasticLoadBalancingV2::LoadBalancer", {}, "medium", 16),
        ("AWS::RDS::DBInstance", {}, "medium", 12),
        ("AWS::EC2::Instance", {}, "low", 8),
        ("AWS::ECS::Service", {"LaunchType": "FARGATE"}, "low", 9),
        ("AWS::EC2::VPCEndpoint", {"VpcEndpointType": "Interface"}, "low", 7),
        ("AWS::ElastiCache::CacheCluster", {}, "medium", 12),
    ],
)
def test_table_types_produce_a_finding_with_cost(resource_type, props, severity, cost):
    (item,) = run(tpl(**one(resource_type, **props))).findings
    assert (item.severity.value, item.estimated_monthly_usd) == (severity, cost)


def test_opensearch_serverless_has_a_price_range():
    result = run(tpl(**one("AWS::OpenSearchServerless::Collection")))
    (item,) = result.findings
    assert item.severity.value == "high"
    assert item.evidence["max_monthly_usd"] == 350
    assert result.summary["estimated_fixed_monthly_usd"]["min"] == 175
    assert result.summary["estimated_fixed_monthly_usd"]["max"] == 350


@pytest.mark.parametrize("resource_type", ["AWS::RDS::DBCluster", "AWS::OpenSearchService::Domain"])
def test_types_without_a_price_say_cost_not_estimated(resource_type):
    result = run(tpl(**one(resource_type)))
    (item,) = result.findings
    assert item.estimated_monthly_usd is None
    assert item.message_key == "GD-004.cost_unknown"  # gitleaks:allow (message key, not a secret)
    assert item.severity.value == "low"
    assert result.summary["cost_not_estimated"] == 1
    assert result.summary["estimated_fixed_monthly_usd"]["max"] == 0


@pytest.mark.parametrize(
    "resource_type, props",
    [
        ("AWS::EC2::VPCEndpoint", {"VpcEndpointType": "Gateway"}),
        ("AWS::EC2::VPCEndpoint", {}),
        ("AWS::ECS::Service", {"LaunchType": "EC2"}),
        ("AWS::Lambda::Function", {}),
        ("AWS::SQS::Queue", {}),
    ],
)
def test_not_charged_while_idle_means_no_finding(resource_type, props):
    assert run(tpl(**one(resource_type, **props))).findings == []


def test_intrinsic_endpoint_type_is_unverifiable():
    result = run(tpl(**one("AWS::EC2::VPCEndpoint", VpcEndpointType={"Ref": "Kind"})))
    assert result.findings == []
    assert result.summary["unverifiable_values"] == 1


def test_threshold_is_only_a_warning_line_not_a_severity():
    template = tpl(**one("AWS::ElasticLoadBalancingV2::LoadBalancer"))  # USD 16
    assert run(template, threshold=20).summary["monthly_threshold"] == {"usd": 20, "exceeded": False}
    result = run(template, threshold=10)
    assert result.summary["monthly_threshold"] == {"usd": 10, "exceeded": True}
    assert result.findings[0].severity.value == "medium"  # unchanged


def test_cost_table_is_versioned_with_region():
    table = load_cost_table()
    assert table["region"] == "us-east-2"
    assert "reference list prices" in table["note"]
    assert table["version"]
