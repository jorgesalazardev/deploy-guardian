"""Renderiza el comentario del PR en Markdown (en por defecto, es opcional)."""

from __future__ import annotations

import re
from typing import Any

from guardian import messages
from guardian.analyzer import AnalysisResult
from guardian.explain import Explanation

MARKER = "<!-- deploy-guardian:v1 -->"
_EMOJI = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🔵"}

_UI: dict[str, dict[str, str]] = {
    "en": {
        "heading": "## 🛡️ Deploy Guardian — {title}",
        "title_block": "⛔ Critical risks found",
        "title_warn": "⚠️ Risks to review",
        "title_ok": "✅ No risks with the current rules",
        "critical": "🔴 Critical",
        "high": "🟠 High",
        "medium": "🟡 Medium",
        "low": "🔵 Low",
        "cost": "**Approximate fixed monthly cost of what would be left running: ~USD {cost}** _(reference estimate, not your bill)_",
        "unpriced": "_{count} running resource(s) have no price estimate yet._",
        "threshold": "⚠️ The estimate is above your monthly threshold of USD {threshold}.",
        "found": "### What I found",
        "col_rule": "Rule",
        "col_resource": "Resource",
        "col_what": "What happens",
        "col_fix": "How to fix it",
        "explanation": "💬 Plain-language explanation (generated with Amazon Nova Lite)",
        "footer": "The rules are fixed and decide the severity; the AI only explains. Values I could not verify: {unverifiable}. Version 1",
        "link": "How it works",
    },
    "es": {
        "heading": "## 🛡️ Deploy Guardian — {title}",
        "title_block": "⛔ Hay riesgos críticos",
        "title_warn": "⚠️ Hay riesgos para revisar",
        "title_ok": "✅ Sin riesgos con las reglas actuales",
        "critical": "🔴 Críticos",
        "high": "🟠 Altos",
        "medium": "🟡 Medios",
        "low": "🔵 Bajos",
        "cost": "**Costo fijo mensual aproximado de lo que quedaría encendido: ~USD {cost}** _(estimación de referencia, no es tu factura)_",
        "unpriced": "_{count} recurso(s) encendido(s) aún no tienen estimación de precio._",
        "threshold": "⚠️ La estimación supera tu umbral mensual de USD {threshold}.",
        "found": "### Qué encontré",
        "col_rule": "Regla",
        "col_resource": "Recurso",
        "col_what": "Qué pasa",
        "col_fix": "Cómo arreglarlo",
        "explanation": "💬 Explicación en lenguaje sencillo (generada con Amazon Nova Lite)",
        "footer": "Las reglas son fijas y deciden la severidad; la IA solo explica. Valores que no pude verificar: {unverifiable}. Versión 1",
        "link": "Cómo funciona",
    },
}


def render_comment(
    result: AnalysisResult,
    explanation: Explanation | None = None,
    lang: str = "en",
    repo_url: str | None = None,
) -> str:
    lang = lang if lang in _UI else "en"
    ui = _UI[lang]
    summary = result.summary
    title = ui["title_" + {"block": "block", "warn": "warn", "ok": "ok"}[result.verdict]]

    parts = [MARKER, ui["heading"].format(title=title), _counts_table(summary, ui)]
    parts += _cost_lines(summary, ui)
    if result.findings:
        parts.append(ui["found"] + "\n" + _findings_table(result, ui, lang))
    if explanation is not None and explanation.status == "ok" and explanation.text_md:
        parts.append(f"<details><summary>{ui['explanation']}</summary>\n\n{explanation.text_md}\n\n</details>")
    parts.append(_footer(summary, ui, repo_url))
    return "\n\n".join(parts) + "\n"


def _counts_table(summary: dict[str, Any], ui: dict[str, str]) -> str:
    keys = ("critical", "high", "medium", "low")
    return "\n".join(
        [
            "| " + " | ".join(ui[k] for k in keys) + " |",
            "|:--:|:--:|:--:|:--:|",
            "| " + " | ".join(str(summary[k]) for k in keys) + " |",
        ]
    )


def _cost_lines(summary: dict[str, Any], ui: dict[str, str]) -> list[str]:
    lines: list[str] = []
    cost = summary["estimated_fixed_monthly_usd"]
    if cost["max"] > 0:
        text = messages.format_usd(cost["min"])
        if cost["max"] != cost["min"]:
            text += "–" + messages.format_usd(cost["max"])
        lines.append(ui["cost"].format(cost=text))
    if summary["cost_not_estimated"]:
        lines.append(ui["unpriced"].format(count=summary["cost_not_estimated"]))
    threshold = summary["monthly_threshold"]
    if threshold["exceeded"]:
        lines.append(ui["threshold"].format(threshold=messages.format_usd(threshold["usd"])))
    return lines


def _findings_table(result: AnalysisResult, ui: dict[str, str], lang: str) -> str:
    rows = [
        f"| | {ui['col_rule']} | {ui['col_resource']} | {ui['col_what']} | {ui['col_fix']} |",
        "|---|---|---|---|---|",
    ]
    for item in result.findings:
        logical_id = re.sub(r"[^A-Za-z0-9]", "", item.logical_id)[:64] or "?"
        resource = f"\x60{logical_id}\x60 ({messages.short_type(item.type)})"
        what = _cell(messages.text(lang, item.message_key, "what", item))
        fix = _cell(messages.text(lang, item.message_key, "fix", item))
        rows.append(f"| {_EMOJI[item.severity.value]} | {item.rule_id} | {resource} | {what} | {fix} |")
    return "\n".join(rows)


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _footer(summary: dict[str, Any], ui: dict[str, str], repo_url: str | None) -> str:
    text = ui["footer"].format(unverifiable=summary["unverifiable_values"])
    if repo_url:
        text += f" · [{ui['link']}]({repo_url})"
    return f"<sub>{text}</sub>"
