import json

from guardian.explain import (
    MAX_TEXT_CHARS,
    BedrockExplainer,
    Explanation,
    GuardedExplainer,
    NullExplainer,
    build_prompt_payload,
    clean_model_text,
)
from guardian.quota import InMemoryQuotaStore
from tests.conftest import run, tpl

SECRET = "SECRET-MARKER-123"


def findings():
    template = tpl(
        **{
            "Bad-Id!": {"Type": "AWS::S3::Bucket", "Properties": {"BucketName": SECRET, "AccessControl": "PublicRead"}},
        }
    )
    return run(template).findings


class FakeBedrock:
    def __init__(self, text="Plain explanation.", error=None):
        self.calls, self._text, self._error = [], text, error

    def converse(self, **kwargs):
        self.calls.append(kwargs)
        if self._error:
            raise self._error
        return {"output": {"message": {"content": [{"text": self._text}]}}}


def test_null_explainer_returns_its_status():
    assert NullExplainer().explain([], "en") == Explanation("skipped")
    assert NullExplainer("disabled").explain([], "en").status == "disabled"


def test_bedrock_ok_uses_the_caps_and_returns_text():
    client = FakeBedrock()
    result = BedrockExplainer(client=client).explain(findings(), "en")
    assert result == Explanation("ok", "amazon.nova-lite-v1:0", "Plain explanation.")
    call = client.calls[0]
    assert call["modelId"] == "amazon.nova-lite-v1:0"
    assert call["inferenceConfig"] == {"maxTokens": 500, "temperature": 0.2}
    assert "plain English" in call["system"][0]["text"]


def test_bedrock_prompt_has_only_structured_fields_never_template_content():
    client = FakeBedrock()
    BedrockExplainer(client=client).explain(findings(), "es")
    sent = json.dumps(client.calls[0])
    assert SECRET not in sent
    payload = json.loads(client.calls[0]["messages"][0]["content"][0]["text"])
    assert payload["language"] == "Spanish"
    assert payload["findings"][0]["logical_id"] == "BadId"  # cleaned to [A-Za-z0-9]
    assert set(payload["findings"][0]) == {
        "rule_id",
        "severity",
        "resource_type",
        "logical_id",
        "title",
        "meaning",
        "estimated_monthly_usd",
        "evidence",
    }
    assert "plain Spanish" in client.calls[0]["system"][0]["text"]


def test_bedrock_failure_degrades_to_error():
    assert BedrockExplainer(client=FakeBedrock(error=TimeoutError())).explain(findings(), "en").status == "error"


def test_bedrock_unexpected_response_shape_degrades_to_error():
    class Broken:
        def converse(self, **kwargs):
            return {"output": {}}

    assert BedrockExplainer(client=Broken()).explain(findings(), "en").status == "error"


def test_model_text_with_links_or_html_is_discarded():
    for bad in ("see https://x.example", "<b>hi</b>", "[a](b)", "   "):
        assert clean_model_text(bad) is None
        assert BedrockExplainer(client=FakeBedrock(text=bad)).explain(findings(), "en").status == "error"


def test_model_text_is_truncated():
    assert len(clean_model_text("a" * 5000)) == MAX_TEXT_CHARS == 1500


def test_prompt_payload_is_stable():
    assert build_prompt_payload(findings(), "en")["language"] == "English"


def guarded(inner=None, enabled=True, cap=2, quota=None):
    return GuardedExplainer(
        inner or BedrockExplainer(client=FakeBedrock()),
        quota or InMemoryQuotaStore(),
        lambda: enabled,
        cap,
        today=lambda: "2026-12-13",
    )


def test_guarded_disabled_switch():
    assert guarded(enabled=False).explain(findings(), "en").status == "disabled"


def test_guarded_quota_is_enforced_per_day():
    explainer = guarded(cap=2)
    statuses = [explainer.explain(findings(), "en").status for _ in range(3)]
    assert statuses == ["ok", "ok", "quota_exceeded"]


def test_guarded_does_not_call_the_model_when_over_quota():
    client = FakeBedrock()
    explainer = guarded(BedrockExplainer(client=client), cap=0)
    assert explainer.explain(findings(), "en").status == "quota_exceeded"
    assert client.calls == []


def test_guarded_quota_backend_failure_degrades_to_error():
    class Broken:
        def try_consume(self, day, cap):
            raise RuntimeError("table missing")

    assert guarded(quota=Broken()).explain(findings(), "en").status == "error"


def test_explanation_to_dict_omits_empty_fields():
    assert Explanation("disabled").to_dict() == {"status": "disabled"}
    assert Explanation("ok", "m", "t").to_dict() == {"status": "ok", "model": "m", "text_md": "t"}


def test_prompt_tells_the_model_not_to_invert_block_public_access():
    from guardian.explain import system_prompt

    for lang in ("en", "es"):
        prompt = system_prompt(lang)
        assert "never reverse it" in prompt
        assert "'Block Public Access is turned off' means the S3 protection is disabled" in prompt
        assert "CAN become public" in prompt
        assert "untranslated" in prompt


def test_payload_carries_the_exact_meaning_of_each_finding():
    payload = build_prompt_payload(findings(), "es")
    assert "public ACL" in payload["findings"][0]["meaning"]


def test_block_public_access_meaning_says_the_protection_is_disabled():
    from guardian.explain import MEANINGS

    template = tpl(
        B={"Type": "AWS::S3::Bucket", "Properties": {"PublicAccessBlockConfiguration": {"BlockPublicAcls": False}}}
    )
    keys = [f.message_key for f in run(template).findings]
    assert "GD-001.public_access_block" in keys
    meaning = MEANINGS["GD-001.public_access_block"]
    assert "DISABLED" in meaning and "CAN become public" in meaning
    assert "does NOT mean that public access is blocked" in meaning


def test_every_message_key_has_a_meaning():
    from guardian.explain import MEANINGS
    from guardian.messages import MESSAGES

    assert set(MESSAGES) <= set(MEANINGS)
