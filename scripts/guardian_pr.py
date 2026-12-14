#!/usr/bin/env python3
"""GitHub Action helper: analyze the PR templates with guardian-analyze and upsert one PR comment.

Steps: find templates (cdk synth output and/or a glob) -> invoke the Lambda directly with the
AWS CLI (credentials come from OIDC) -> post or update the sticky comment with the GitHub API
-> exit 1 when the verdict is "block" and failing on block is enabled.

Only the standard library is used (plus the AWS CLI and Node.js, both on GitHub runners).
"""

from __future__ import annotations

import glob
import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

MARKER = "<!-- deploy-guardian:v1 -->"
SCHEMA_VERSION = "1"
MAX_BODY_BYTES = 1024 * 1024  # direct invocation limit of the Lambda
MAX_COMMENT_CHARS = 65000  # GitHub limit is 65536
REPO_ROOT = Path(__file__).resolve().parent.parent
YAML_SUFFIXES = (".yaml", ".yml")
VERDICT_RANK = {"ok": 0, "warn": 1, "block": 2}

Invoker = Callable[[dict], dict]
GitHubApi = Callable[[str, str, "dict | None"], Any]


class GuardianCiError(Exception):
    """A problem that stops the Action with a readable message."""


# ---- templates --------------------------------------------------------------------------


def find_templates(cdk_out: str | None, patterns: Iterable[str], root: Path = Path(".")) -> list[Path]:
    """Synthesized templates first, then the files matched by the glob patterns (sorted, no duplicates)."""
    found: list[Path] = []
    if cdk_out:
        found.extend(sorted((root / cdk_out).rglob("*.template.json")))
    for pattern in patterns:
        pattern = pattern.strip()
        if not pattern:
            continue
        for match in sorted(glob.glob(str(root / pattern), recursive=True)):
            path = Path(match)
            if path.is_file() and "node_modules" not in path.parts and path not in found:
                found.append(path)
    return found


def parse_patterns(value: str | None) -> list[str]:
    """Comma- or newline-separated glob patterns."""
    if not value:
        return []
    return [part.strip() for part in value.replace("\n", ",").split(",") if part.strip()]


def yaml_to_json(path: Path) -> Any:
    """Convert a CloudFormation YAML file with Node.js and the vendored js-yaml (handles !Ref, !GetAtt...)."""
    helper = REPO_ROOT / "scripts" / "yaml_to_json.js"
    try:
        done = subprocess.run(["node", str(helper), str(path)], capture_output=True, text=True, timeout=60)
    except FileNotFoundError:
        raise GuardianCiError(f"{path}: YAML templates need Node.js on the runner") from None
    if done.returncode != 0:
        raise GuardianCiError(f"{path}: cannot parse YAML ({done.stderr.strip()[:300]})")
    return json.loads(done.stdout)


def load_template(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    try:
        data = json.loads(text)
    except ValueError:
        if path.suffix.lower() in YAML_SUFFIXES or not text.lstrip().startswith("{"):
            data = yaml_to_json(path)
        else:
            raise GuardianCiError(f"{path}: not valid JSON") from None
    if not isinstance(data, dict) or not isinstance(data.get("Resources"), dict):
        raise GuardianCiError(f"{path}: not a CloudFormation template (no Resources)")
    return data


def load_changeset(path: str | None) -> dict | None:
    if not path:
        return None
    file = Path(path)
    if not file.is_file():
        raise GuardianCiError(f"change set file not found: {path}")
    data = json.loads(file.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise GuardianCiError(f"{path}: the change set must be a JSON object")
    return data


def build_request(template: dict | None, changeset: dict | None, lang: str, context: Mapping[str, Any]) -> dict:
    inputs: dict[str, Any] = {}
    if template is not None:
        inputs["template"] = template
    if changeset is not None:
        inputs["changeset"] = changeset
    return {
        "schema_version": SCHEMA_VERSION,
        "source": {"tool": "github-action"},
        "inputs": inputs,
        "options": {"lang": lang if lang in ("en", "es") else "en", "explain": True},
        "context": dict(context),
    }


# ---- Lambda -------------------------------------------------------------------------------


def invoke_lambda(function_name: str, request: dict, region: str) -> dict:
    """Direct (synchronous) invocation with the AWS CLI."""
    payload = json.dumps(request)
    if len(payload.encode("utf-8")) > MAX_BODY_BYTES:
        raise GuardianCiError("the request is larger than 1 MB")
    with tempfile.TemporaryDirectory() as tmp:
        request_file, response_file = Path(tmp) / "request.json", Path(tmp) / "response.json"
        request_file.write_text(payload, encoding="utf-8")
        command = [
            "aws",
            "lambda",
            "invoke",
            "--function-name",
            function_name,
            "--region",
            region,
            "--cli-binary-format",
            "raw-in-base64-out",
            "--payload",
            f"file://{request_file}",
            "--cli-read-timeout",
            "60",
            str(response_file),
        ]
        done = subprocess.run(command, capture_output=True, text=True)
        if done.returncode != 0:
            raise GuardianCiError(f"aws lambda invoke failed: {done.stderr.strip()[:500]}")
        meta = json.loads(done.stdout or "{}")
        body = json.loads(response_file.read_text(encoding="utf-8"))
    if meta.get("FunctionError"):
        raise GuardianCiError(f"the Lambda returned an error: {str(body)[:300]}")
    if "error" in body:
        error = body["error"]
        raise GuardianCiError(f"analysis rejected: {error.get('code')}: {error.get('message')}")
    return body


# ---- comment ------------------------------------------------------------------------------


def combine_comments(results: list[tuple[str, dict]]) -> str:
    """One comment for all templates. Each report keeps its own marker-led body."""
    if len(results) == 1:
        return results[0][1]["comment_markdown"]
    parts = [MARKER, "## Deploy Guardian", ""]
    for name, body in results:
        report = body["comment_markdown"].replace(MARKER, "", 1).strip()
        parts += [f"### Template: {name}", "", report, ""]
    return "\n".join(parts).rstrip() + "\n"


def worst_verdict(results: list[tuple[str, dict]]) -> str:
    return max((body.get("verdict", "ok") for _, body in results), key=lambda v: VERDICT_RANK.get(v, 0))


def trim_comment(text: str) -> str:
    if len(text) <= MAX_COMMENT_CHARS:
        return text
    return text[:MAX_COMMENT_CHARS] + "\n\n_(comment truncated)_\n"


def upsert_comment(api: GitHubApi, repo: str, pr: int, body: str) -> str:
    """Update the comment that carries the marker, or create it. Returns 'updated' or 'created'."""
    existing = None
    page = 1
    while True:
        comments = api("GET", f"/repos/{repo}/issues/{pr}/comments?per_page=100&page={page}", None) or []
        for comment in comments:
            if MARKER in (comment.get("body") or ""):
                existing = comment
                break
        if existing or len(comments) < 100:
            break
        page += 1
    if existing:
        api("PATCH", f"/repos/{repo}/issues/comments/{existing['id']}", {"body": body})
        return "updated"
    api("POST", f"/repos/{repo}/issues/{pr}/comments", {"body": body})
    return "created"


def github_api(token: str, api_url: str = "https://api.github.com") -> GitHubApi:
    def call(method: str, path: str, data: dict | None) -> Any:
        request = urllib.request.Request(
            api_url + path,
            method=method,
            data=json.dumps(data).encode("utf-8") if data is not None else None,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "Content-Type": "application/json",
                "User-Agent": "deploy-guardian-action",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raise GuardianCiError(f"GitHub API {method} {path.split('?')[0]} failed: HTTP {exc.code}") from None
        return json.loads(raw) if raw else None

    return call


# ---- main ---------------------------------------------------------------------------------


def env_flag(value: str | None, default: bool) -> bool:
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def pr_context(event_path: str | None) -> tuple[str | None, int | None, str | None]:
    if not event_path or not Path(event_path).is_file():
        return None, None, None
    event = json.loads(Path(event_path).read_text(encoding="utf-8"))
    pr = event.get("pull_request") or {}
    return event.get("repository", {}).get("full_name"), pr.get("number"), (pr.get("head") or {}).get("sha")


def main(env: Mapping[str, str] = os.environ, invoke: Invoker | None = None, api: GitHubApi | None = None) -> int:
    try:
        repo, pr, sha = pr_context(env.get("GITHUB_EVENT_PATH"))
        repo = env.get("GITHUB_REPOSITORY") or repo
        if not repo or not pr:
            raise GuardianCiError("not running on a pull request (no PR number)")
        token = env.get("GITHUB_TOKEN")
        if api is None:
            if not token:
                raise GuardianCiError("GITHUB_TOKEN is not set")
            api = github_api(token, env.get("GITHUB_API_URL", "https://api.github.com"))

        patterns = parse_patterns(env.get("GUARDIAN_TEMPLATE_GLOB"))
        templates = find_templates(env.get("GUARDIAN_CDK_OUT") or None, patterns)
        changeset = load_changeset(env.get("GUARDIAN_CHANGESET") or None)
        if not templates and changeset is None:
            print("Deploy Guardian: no CloudFormation templates found; nothing to analyze.")
            return 0

        lang = env.get("GUARDIAN_LANG") or "en"
        function_name = env.get("GUARDIAN_FUNCTION") or "guardian-analyze"
        region = env.get("AWS_REGION") or "us-east-2"
        invoke = invoke or (lambda request: invoke_lambda(function_name, request, region))
        context = {"repo": repo, "pr": pr, "sha": sha}

        results: list[tuple[str, dict]] = []
        for path in templates:
            # El change set se envía junto con la primera plantilla (o solo, si no hay plantillas)
            cs = changeset if not results else None
            results.append((path.as_posix(), invoke(build_request(load_template(path), cs, lang, context))))
        if not templates:
            results.append(("change set", invoke(build_request(None, changeset, lang, context))))

        action = upsert_comment(api, repo, int(pr), trim_comment(combine_comments(results)))
        verdict = worst_verdict(results)
        print(f"Deploy Guardian: {len(results)} template(s) analyzed, verdict={verdict}, comment {action}.")
        if verdict == "block" and env_flag(env.get("GUARDIAN_FAIL_ON_BLOCK"), True):
            print("::error::Deploy Guardian found critical risks (verdict: block).")
            return 1
        return 0
    except GuardianCiError as error:
        print(f"::error::Deploy Guardian: {error}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
