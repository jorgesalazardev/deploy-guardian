import base64
import json
import logging

import pytest

from guardian import handler as handler_module
from guardian.explain import Explanation, NullExplainer
from guardian.handler import HTTP_BODY_LIMIT, GuardianApp
from tests.conftest import load_fixture

SECRET = "SECRET-MARKER-123"


class FakeExplainer:
    def explain(self, findings, lang):
        return Explanation("ok", "fake-model", "Explanation for " + lang)


def app(explainer=None):
    return GuardianApp(explainer or NullExplainer("disabled"), repo_url="https://example.com/deploy-guardian")


def http(method, path, body=None, base64_body=False):
    raw = body if isinstance(body, (str, bytes)) or body is None else json.dumps(body)
    if base64_body:
        raw = base64.b64encode(raw.encode()).decode()
    return {
        "requestContext": {"http": {"method": method, "path": path}},
        "rawPath": path,
        "body": raw,
        "isBase64Encoded": base64_body,
    }


def payload(**overrides):
    body = {
        "schema_version": "1",
        "inputs": {
            "template": load_fixture("templates", "risky_stack.json"),
            "changeset": load_fixture("changesets", "rds_replacement.json"),
        },
        "options": {"lang": "en", "explain": True},
    }
    body.update(overrides)
    return body


def call(event, explainer=None):
    response = app(explainer).handle(event)
    return response["statusCode"], json.loads(response["body"]) if response["body"] else None, response


def test_health():
    status, body, _ = call(http("GET", "/v1/health"))
    assert (status, body) == (200, {"status": "ok", "version": "1"})


@pytest.mark.parametrize("path", ["/v1/analyze", "/v1/demo/analyze", "/v1/analyze/"])
def test_analyze_returns_the_contract(path):
    status, body, response = call(http("POST", path, payload()))
    assert status == 200
    assert response["headers"]["Content-Type"] == "application/json"
    assert response["headers"]["Access-Control-Allow-Origin"] == "*"
    assert set(body) == {
        "schema_version",
        "request_id",
        "verdict",
        "summary",
        "findings",
        "explanation",
        "comment_markdown",
    }
    assert body["verdict"] == "block"
    assert [f["rule_id"] for f in body["findings"]] == ["GD-001", "GD-002", "GD-005", "GD-004", "GD-004"]
    assert body["summary"]["critical"] == 3
    assert body["explanation"] == {"status": "disabled"}
    assert body["comment_markdown"].startswith("<!-- deploy-guardian:v1 -->")
    assert {"rule_id", "severity", "resource", "change", "title", "evidence", "estimated_monthly_usd", "fix"} <= set(
        body["findings"][0]
    )


def test_direct_invocation_matches_http():
    _, via_http, _ = call(http("POST", "/v1/analyze", payload()))
    via_direct = app().handle(payload())
    assert via_direct["findings"] == via_http["findings"]
    assert via_direct["verdict"] == via_http["verdict"]
    assert via_direct["summary"] == via_http["summary"]


def test_spanish_option_changes_text_not_decisions():
    _, english, _ = call(http("POST", "/v1/analyze", payload()))
    _, spanish, _ = call(http("POST", "/v1/analyze", payload(options={"lang": "es"})))
    assert [f["rule_id"] for f in english["findings"]] == [f["rule_id"] for f in spanish["findings"]]
    assert english["findings"][-2]["title"] != spanish["findings"][-2]["title"]
    assert "Riesgos" in spanish["comment_markdown"] or "riesgos" in spanish["comment_markdown"]


def test_default_language_is_english():
    body = payload()
    del body["options"]
    _, data, _ = call(http("POST", "/v1/analyze", body))
    assert "Critical risks found" in data["comment_markdown"]


def test_ai_explanation_is_included_when_the_explainer_works():
    _, data, _ = call(http("POST", "/v1/analyze", payload()), FakeExplainer())
    assert data["explanation"] == {"status": "ok", "model": "fake-model", "text_md": "Explanation for en"}
    assert "<details>" in data["comment_markdown"]


def test_explain_false_and_clean_templates_skip_the_ai():
    _, data, _ = call(http("POST", "/v1/analyze", payload(options={"explain": False})), FakeExplainer())
    assert data["explanation"] == {"status": "skipped"}
    clean = payload(inputs={"template": load_fixture("templates", "clean.json")})
    _, data, _ = call(http("POST", "/v1/analyze", clean), FakeExplainer())
    assert data["explanation"] == {"status": "skipped"}
    assert data["verdict"] == "ok"
    assert "No risks with the current rules" in data["comment_markdown"]


def test_template_only_and_changeset_only_are_valid():
    only_template = payload(inputs={"template": load_fixture("templates", "public_s3.json")})
    only_changes = payload(inputs={"changeset": load_fixture("changesets", "rds_replacement.json")})
    assert call(http("POST", "/v1/analyze", only_template))[0] == 200
    _, data, _ = call(http("POST", "/v1/analyze", only_changes))
    assert [f["rule_id"] for f in data["findings"]] == ["GD-005"]


def test_template_as_json_string_and_base64_body():
    as_string = payload(inputs={"template": json.dumps(load_fixture("templates", "nat_gateway.json"))})
    assert call(http("POST", "/v1/analyze", as_string))[0] == 200
    assert call(http("POST", "/v1/analyze", payload(), base64_body=True))[0] == 200


def test_threshold_option_is_reflected_in_the_summary():
    _, data, _ = call(http("POST", "/v1/analyze", payload(options={"monthly_threshold_usd": 100})))
    assert data["summary"]["monthly_threshold"] == {"usd": 100, "exceeded": False}


# ---- errors ----


def error_of(event):
    status, body, _ = call(event)
    assert set(body["error"]) == {"code", "message", "request_id"}
    return status, body["error"]["code"]


def test_invalid_json_is_400():
    assert error_of(http("POST", "/v1/analyze", "{broken")) == (400, "invalid_json")
    assert error_of(http("POST", "/v1/analyze", "[1, 2]")) == (400, "invalid_json")


def test_missing_inputs_is_400():
    assert error_of(http("POST", "/v1/analyze", {"schema_version": "1"})) == (400, "missing_inputs")
    assert error_of(http("POST", "/v1/analyze", payload(inputs={}))) == (400, "missing_inputs")
    assert error_of(http("POST", "/v1/analyze", payload(inputs={"template": {"Parameters": {}}}))) == (
        400,
        "missing_inputs",
    )


def test_body_over_100kb_is_413_on_http_but_not_on_direct_invocation():
    big = payload()
    big["inputs"]["template"]["Resources"]["Padding"] = {
        "Type": "AWS::SQS::Queue",
        "Properties": {"X": "a" * HTTP_BODY_LIMIT},
    }
    assert error_of(http("POST", "/v1/analyze", big)) == (413, "payload_too_large")
    assert "error" not in app().handle(big)


def test_terraform_and_unknown_schema_are_422():
    assert error_of(http("POST", "/v1/analyze", payload(inputs={"terraform_plan": {}}))) == (422, "unsupported_input")
    assert error_of(http("POST", "/v1/analyze", payload(schema_version="2"))) == (422, "unsupported_schema_version")


def test_unknown_route_is_404_and_options_is_204_with_cors():
    assert error_of(http("GET", "/v1/analyze")) == (404, "not_found")
    status, body, response = call(http("OPTIONS", "/v1/analyze"))
    assert (status, body) == (204, None)
    assert "POST" in response["headers"]["Access-Control-Allow-Methods"]


def test_direct_invocation_errors_use_the_same_error_shape():
    assert app().handle({"schema_version": "1"})["error"]["code"] == "missing_inputs"


def test_unexpected_errors_are_500_without_leaking_template_data(monkeypatch, caplog):
    def explode(*args, **kwargs):
        raise RuntimeError(SECRET)

    monkeypatch.setattr(handler_module, "analyze", explode)
    body = payload()
    body["inputs"]["template"]["Resources"]["Uploads"]["Properties"]["BucketName"] = SECRET
    with caplog.at_level(logging.DEBUG):
        status, data, response = call(http("POST", "/v1/analyze", body))
    assert status == 500
    assert data["error"]["code"] == "internal_error"
    assert SECRET not in response["body"]
    assert SECRET not in caplog.text


def test_logs_never_contain_template_content(caplog):
    body = payload()
    body["inputs"]["template"]["Resources"]["Uploads"]["Properties"]["BucketName"] = SECRET
    with caplog.at_level(logging.DEBUG):
        call(http("POST", "/v1/analyze", body), FakeExplainer())
    assert "analysis request_id=" in caplog.text
    assert SECRET not in caplog.text


def test_lambda_handler_defaults_to_the_ai_off(monkeypatch):
    monkeypatch.setattr(handler_module, "_app", None)
    monkeypatch.delenv("GUARDIAN_AI_MODE", raising=False)
    response = handler_module.lambda_handler(http("POST", "/v1/analyze", payload()))
    assert json.loads(response["body"])["explanation"] == {"status": "disabled"}
