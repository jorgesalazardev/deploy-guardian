import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import guardian_pr as gp  # noqa: E402

MARKER = gp.MARKER


def report(verdict="ok", name="A"):
    return {"verdict": verdict, "comment_markdown": f"{MARKER}\n## report {name}\n"}


class FakeApi:
    def __init__(self, comments=None):
        self.comments = list(comments or [])
        self.calls = []

    def __call__(self, method, path, data):
        self.calls.append((method, path, data))
        if method == "GET":
            page = int(path.rsplit("page=", 1)[1])
            return self.comments[(page - 1) * 100 : page * 100]
        return {}


def write_event(tmp_path, number=7):
    event = {"repository": {"full_name": "owner/repo"}, "pull_request": {"number": number, "head": {"sha": "abc123"}}}
    path = tmp_path / "event.json"
    path.write_text(json.dumps(event))
    return str(path)


# ---- discovery ---------------------------------------------------------------------------


def test_find_templates_combines_cdk_output_and_glob(tmp_path):
    (tmp_path / "infra/cdk.out/assembly-X").mkdir(parents=True)
    (tmp_path / "infra/cdk.out/Stack.template.json").write_text("{}")
    (tmp_path / "infra/cdk.out/assembly-X/Nested.template.json").write_text("{}")
    (tmp_path / "infra/cdk.out/manifest.json").write_text("{}")
    (tmp_path / "templates").mkdir()
    (tmp_path / "templates/app.yaml").write_text("Resources: {}")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules/dep.yaml").write_text("Resources: {}")
    found = gp.find_templates("infra/cdk.out", ["templates/**/*.yaml", "**/*.yaml"], tmp_path)
    names = [p.relative_to(tmp_path).as_posix() for p in found]
    assert names == [
        "infra/cdk.out/Stack.template.json",
        "infra/cdk.out/assembly-X/Nested.template.json",
        "templates/app.yaml",
    ]


def test_parse_patterns_accepts_commas_and_newlines():
    assert gp.parse_patterns("a/*.json, b/*.yaml\nc.yml") == ["a/*.json", "b/*.yaml", "c.yml"]
    assert gp.parse_patterns("") == []


def test_load_template_reads_json_and_cloudformation_yaml(tmp_path):
    js = tmp_path / "a.json"
    js.write_text(json.dumps({"Resources": {"B": {"Type": "AWS::S3::Bucket"}}}))
    assert gp.load_template(js)["Resources"]["B"]["Type"] == "AWS::S3::Bucket"
    yml = tmp_path / "a.yaml"
    yml.write_text("Resources:\n  B:\n    Type: AWS::S3::Bucket\n    Properties:\n      BucketName: !Ref Name\n")
    assert gp.load_template(yml)["Resources"]["B"]["Properties"]["BucketName"] == {"Ref": "Name"}


def test_load_template_rejects_non_templates(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text('{"foo": 1}')
    with pytest.raises(gp.GuardianCiError):
        gp.load_template(bad)


# ---- request and comment -------------------------------------------------------------------


def test_request_follows_the_direct_invocation_contract():
    req = gp.build_request({"Resources": {}}, None, "es", {"repo": "o/r", "pr": 3})
    assert req["schema_version"] == "1"
    assert req["source"] == {"tool": "github-action"}
    assert req["inputs"] == {"template": {"Resources": {}}}
    assert req["options"]["lang"] == "es"
    assert gp.build_request({"Resources": {}}, None, "fr", {})["options"]["lang"] == "en"
    assert "changeset" not in gp.build_request({"Resources": {}}, None, "en", {})["inputs"]
    assert gp.build_request(None, {"Changes": []}, "en", {})["inputs"] == {"changeset": {"Changes": []}}


def test_single_template_comment_is_the_report_itself():
    assert gp.combine_comments([("a.json", report())]) == report()["comment_markdown"]


def test_multiple_templates_share_one_comment_with_one_marker():
    text = gp.combine_comments([("a.json", report(name="A")), ("b.json", report("block", "B"))])
    assert text.count(MARKER) == 1 and text.startswith(MARKER)
    assert "### Template: a.json" in text and "report B" in text


def test_worst_verdict():
    assert gp.worst_verdict([("a", report("ok")), ("b", report("warn"))]) == "warn"
    assert gp.worst_verdict([("a", report("warn")), ("b", report("block"))]) == "block"


def test_upsert_creates_when_no_marker_comment_exists():
    api = FakeApi([{"id": 1, "body": "unrelated"}])
    assert gp.upsert_comment(api, "o/r", 5, MARKER + " x") == "created"
    assert api.calls[-1] == ("POST", "/repos/o/r/issues/5/comments", {"body": MARKER + " x"})


def test_upsert_updates_the_existing_marker_comment_even_on_a_later_page():
    old = [{"id": i, "body": "other"} for i in range(100)] + [{"id": 500, "body": "text " + MARKER}]
    api = FakeApi(old)
    assert gp.upsert_comment(api, "o/r", 5, MARKER + " new") == "updated"
    assert api.calls[-1] == ("PATCH", "/repos/o/r/issues/comments/500", {"body": MARKER + " new"})
    assert not any(c[0] == "POST" for c in api.calls)


def test_env_flag_defaults_to_true():
    assert gp.env_flag(None, True) is True and gp.env_flag("", True) is True
    assert gp.env_flag("false", True) is False and gp.env_flag("0", True) is False
    assert gp.env_flag("true", False) is True


# ---- main ----------------------------------------------------------------------------------


def setup_pr(tmp_path, monkeypatch, template_verdict="block"):
    (tmp_path / "t.json").write_text(json.dumps({"Resources": {"B": {"Type": "AWS::S3::Bucket"}}}))
    monkeypatch.chdir(tmp_path)
    env = {
        "GITHUB_EVENT_PATH": write_event(tmp_path),
        "GITHUB_REPOSITORY": "owner/repo",
        "GUARDIAN_TEMPLATE_GLOB": "t.json",
    }
    sent = []

    def invoke(request):
        sent.append(request)
        return report(template_verdict)

    return env, sent, invoke


def test_main_posts_comment_and_fails_on_block_by_default(tmp_path, monkeypatch):
    env, sent, invoke = setup_pr(tmp_path, monkeypatch)
    api = FakeApi()
    assert gp.main(env, invoke, api) == 1
    assert sent[0]["source"] == {"tool": "github-action"}
    assert sent[0]["context"] == {"repo": "owner/repo", "pr": 7, "sha": "abc123"}
    assert api.calls[-1][0] == "POST"


def test_main_does_not_fail_when_fail_on_block_is_false(tmp_path, monkeypatch):
    env, _, invoke = setup_pr(tmp_path, monkeypatch)
    env["GUARDIAN_FAIL_ON_BLOCK"] = "false"
    assert gp.main(env, invoke, FakeApi()) == 0


def test_main_passes_on_warn(tmp_path, monkeypatch):
    env, _, invoke = setup_pr(tmp_path, monkeypatch, "warn")
    assert gp.main(env, invoke, FakeApi()) == 0


def test_main_with_nothing_to_analyze_does_not_call_aws_or_github(tmp_path, monkeypatch):
    env, sent, invoke = setup_pr(tmp_path, monkeypatch)
    env["GUARDIAN_TEMPLATE_GLOB"] = "missing/*.json"
    api = FakeApi()
    assert gp.main(env, invoke, api) == 0
    assert sent == [] and api.calls == []


def test_main_reports_analysis_errors_with_exit_code_2(tmp_path, monkeypatch):
    env, _, _ = setup_pr(tmp_path, monkeypatch)

    def failing(request):
        raise gp.GuardianCiError("boom")

    assert gp.main(env, failing, FakeApi()) == 2
