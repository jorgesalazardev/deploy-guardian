import pytest

from tests.conftest import load_fixture, run, severities, tpl


def sg(*rules):
    return {"Type": "AWS::EC2::SecurityGroup", "Properties": {"SecurityGroupIngress": list(rules)}}


def rule(port, cidr="0.0.0.0/0", protocol="tcp", to_port=None, key="CidrIp"):
    return {"IpProtocol": protocol, "FromPort": port, "ToPort": port if to_port is None else to_port, key: cidr}


def test_ssh_fixture_flags_only_port_22():
    result = run(load_fixture("templates", "open_ssh.json"))
    (item,) = [f for f in result.findings if f.rule_id == "GD-002"]
    assert item.severity.value == "critical"
    assert item.evidence == {"ports": "22", "protocol": "tcp", "cidr": "0.0.0.0/0"}


@pytest.mark.parametrize("port", [22, 3389, 3306, 5432, 1433, 27017, 6379])
def test_sensitive_ports_are_critical(port):
    assert severities(run(tpl(S=sg(rule(port)))), "GD-002") == ["critical"]


@pytest.mark.parametrize("port", [8080, 21, 9200])
def test_other_ports_are_high(port):
    assert severities(run(tpl(S=sg(rule(port)))), "GD-002") == ["high"]


@pytest.mark.parametrize("port", [80, 443])
def test_web_ports_are_allowed(port):
    assert run(tpl(S=sg(rule(port)))).findings == []


def test_all_traffic_is_critical():
    result = run(tpl(S=sg({"IpProtocol": "-1", "CidrIp": "0.0.0.0/0"})))
    assert [f.message_key for f in result.findings] == ["GD-002.all_traffic"]
    assert severities(result, "GD-002") == ["critical"]


def test_wide_range_that_covers_a_sensitive_port_is_critical():
    assert severities(run(tpl(S=sg(rule(0, to_port=65535)))), "GD-002") == ["critical"]


def test_range_between_80_and_443_is_high():
    assert severities(run(tpl(S=sg(rule(80, to_port=443)))), "GD-002") == ["high"]


def test_ipv6_is_detected():
    assert severities(run(tpl(S=sg(rule(22, "::/0", key="CidrIpv6")))), "GD-002") == ["critical"]


def test_private_cidr_is_fine():
    assert run(tpl(S=sg(rule(22, "10.0.0.0/8")))).findings == []


def test_standalone_ingress_resource():
    ingress = {"Type": "AWS::EC2::SecurityGroupIngress", "Properties": rule(3306)}
    assert severities(run(tpl(I=ingress)), "GD-002") == ["critical"]


def test_string_ports_are_accepted():
    assert severities(run(tpl(S=sg(rule("22")))), "GD-002") == ["critical"]


def test_icmp_is_out_of_scope():
    assert run(tpl(S=sg({"IpProtocol": "icmp", "FromPort": -1, "ToPort": -1, "CidrIp": "0.0.0.0/0"}))).findings == []


def test_intrinsic_cidr_is_unverifiable():
    result = run(tpl(S=sg(rule(22, {"Ref": "AdminCidr"}))))
    assert result.findings == []
    assert result.summary["unverifiable_values"] == 1
