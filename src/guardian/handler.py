"""Lambda handler: API Gateway HTTP (POST /v1/analyze) e invocación directa, mismo contrato."""

from __future__ import annotations

import base64
import json
import logging
import os
import uuid
from collections.abc import Mapping
from typing import Any

from guardian.analyzer import DEFAULT_MONTHLY_THRESHOLD_USD, analyze
from guardian.explain import Explainer, Explanation
from guardian.models import AnalysisInput, InputError
from guardian.parsers.cfn_changeset import parse_changeset
from guardian.parsers.cfn_template import parse_template
from guardian.render import render_comment

logger = logging.getLogger("guardian.handler")

SCHEMA_VERSION = "1"
HTTP_BODY_LIMIT = 100 * 1024  # demo route: 100 KB
DIRECT_BODY_LIMIT = 1024 * 1024  # direct invocation: 1 MB (CloudFormation template maximum)
ANALYZE_PATHS = ("/v1/analyze", "/v1/demo/analyze")
_CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "content-type",
}


class GuardianApp:
    def __init__(self, explainer: Explainer, repo_url: str | None = None) -> None:
        self._explainer = explainer
        self._repo_url = repo_url

    # ---- entry points -------------------------------------------------

    def handle(self, event: Mapping[str, Any]) -> dict[str, Any]:
        if _is_http_event(event):
            return self._handle_http(event)
        return self._handle_direct(event)

    def _handle_direct(self, event: Mapping[str, Any]) -> dict[str, Any]:
        request_id = str(uuid.uuid4())
        try:
            if len(json.dumps(event)) > DIRECT_BODY_LIMIT:
                raise InputError("payload_too_large", "The request is too large", 413)
            return self._analyze(event, request_id)
        except InputError as error:
            return _error_body(error.code, error.message, request_id)
        except Exception as exc:
            logger.error("unexpected error request_id=%s type=%s", request_id, type(exc).__name__)
            return _error_body("internal_error", "Unexpected error", request_id)

    def _handle_http(self, event: Mapping[str, Any]) -> dict[str, Any]:
        request_id = str(uuid.uuid4())
        method, path = _route(event)
        if method == "OPTIONS":
            return _http(204, None)
        try:
            if method == "GET" and path == "/v1/health":
                return _http(200, {"status": "ok", "version": SCHEMA_VERSION})
            if method == "POST" and path in ANALYZE_PATHS:
                payload = _decode_body(event)
                return _http(200, self._analyze(payload, request_id))
            raise InputError("not_found", "Route not found", 404)
        except InputError as error:
            return _http(error.http_status, _error_body(error.code, error.message, request_id))
        except Exception as exc:
            logger.error("unexpected error request_id=%s type=%s", request_id, type(exc).__name__)
            return _http(500, _error_body("internal_error", "Unexpected error", request_id))

    # ---- core -----------------------------------------------------------

    def _analyze(self, payload: Mapping[str, Any], request_id: str) -> dict[str, Any]:
        if not isinstance(payload, Mapping):
            raise InputError("invalid_json", "The request must be a JSON object")
        if payload.get("schema_version", SCHEMA_VERSION) != SCHEMA_VERSION:
            raise InputError("unsupported_schema_version", "Only schema_version '1' is supported", 422)

        inputs = payload.get("inputs")
        if not isinstance(inputs, Mapping):
            raise InputError("missing_inputs", "Send inputs.template and/or inputs.changeset")
        if "terraform_plan" in inputs:
            raise InputError("unsupported_input", "Terraform plans are not supported yet", 422)
        template, changeset = _json_value(inputs.get("template")), _json_value(inputs.get("changeset"))
        if template is None and changeset is None:
            raise InputError("missing_inputs", "Send inputs.template and/or inputs.changeset")

        data = AnalysisInput(
            resources=parse_template(template) if template is not None else (),
            changes=parse_changeset(changeset) if changeset is not None else (),
        )
        options = payload.get("options") if isinstance(payload.get("options"), Mapping) else {}
        lang = options.get("lang") if options.get("lang") in ("en", "es") else "en"
        threshold = options.get("monthly_threshold_usd")
        if not isinstance(threshold, (int, float)) or isinstance(threshold, bool):
            threshold = DEFAULT_MONTHLY_THRESHOLD_USD

        result = analyze(data, threshold)
        explanation = self._explain(result.findings, lang, options.get("explain", True))
        logger.info(
            "analysis request_id=%s resources=%d changes=%d findings=%d verdict=%s ai=%s",
            request_id,
            len(data.resources),
            len(data.changes),
            len(result.findings),
            result.verdict,
            explanation.status,
        )
        return {
            "schema_version": SCHEMA_VERSION,
            "request_id": request_id,
            "verdict": result.verdict,
            "summary": result.summary,
            "findings": [f.to_dict(lang) for f in result.findings],
            "explanation": explanation.to_dict(),
            "comment_markdown": render_comment(result, explanation, lang, self._repo_url),
        }

    def _explain(self, findings, lang: str, wanted: Any) -> Explanation:
        if wanted is False or not findings:
            return Explanation("skipped")
        return self._explainer.explain(findings, lang)


# ---- helpers --------------------------------------------------------------


def _is_http_event(event: Mapping[str, Any]) -> bool:
    return "http" in event.get("requestContext", {}) or "httpMethod" in event


def _route(event: Mapping[str, Any]) -> tuple[str, str]:
    http = event.get("requestContext", {}).get("http", {})
    method = (http.get("method") or event.get("httpMethod") or "").upper()
    path = http.get("path") or event.get("rawPath") or event.get("path") or ""
    return method, path.rstrip("/") or "/"


def _decode_body(event: Mapping[str, Any]) -> Any:
    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body)
    raw = body if isinstance(body, bytes) else body.encode("utf-8")
    if len(raw) > HTTP_BODY_LIMIT:
        raise InputError("payload_too_large", "The request body is larger than 100 KB", 413)
    try:
        return json.loads(raw)
    except ValueError:
        raise InputError("invalid_json", "The request body is not valid JSON") from None


def _json_value(value: Any) -> Any:
    """Accept an object, or a JSON string holding one."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            raise InputError("invalid_json", "template/changeset is not valid JSON") from None
    return value


def _error_body(code: str, message: str, request_id: str) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "request_id": request_id}}


def _http(status: int, body: Any) -> dict[str, Any]:
    headers = dict(_CORS)
    if body is None:
        return {"statusCode": status, "headers": headers, "body": ""}
    headers["Content-Type"] = "application/json"
    return {"statusCode": status, "headers": headers, "body": json.dumps(body, ensure_ascii=False)}


_app: GuardianApp | None = None


def lambda_handler(event: Mapping[str, Any], context: Any = None) -> dict[str, Any]:
    global _app
    if _app is None:
        from guardian.wiring import build_app  # lazy: boto3 only when the AI is enabled

        _app = build_app(os.environ)
    return _app.handle(event)
