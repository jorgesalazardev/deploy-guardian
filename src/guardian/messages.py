"""Textos fijos de las reglas (en/es). Ningún texto sale del modelo ni de la plantilla."""

from __future__ import annotations

from typing import Any

DEFAULT_LANG = "en"
SUPPORTED_LANGS = ("en", "es")

MESSAGES: dict[str, dict[str, dict[str, str]]] = {
    "GD-001.public_access_block": {
        "en": {
            "title": "S3 bucket: Block Public Access is turned off",
            "what": "The bucket allows public access (Block Public Access is off)",
            "fix": "Enable all 4 Block Public Access options",
        },
        "es": {
            "title": "Bucket S3: Block Public Access está desactivado",
            "what": "El bucket permite acceso público (Block Public Access desactivado)",
            "fix": "Activa las 4 opciones de Block Public Access",
        },
    },
    "GD-001.public_acl": {
        "en": {
            "title": "S3 bucket: public ACL",
            "what": "The bucket has a public ACL ({acl})",
            "fix": "Remove the public ACL and keep Block Public Access enabled",
        },
        "es": {
            "title": "Bucket S3: ACL pública",
            "what": "El bucket tiene una ACL pública ({acl})",
            "fix": "Quita la ACL pública y mantén Block Public Access activado",
        },
    },
    "GD-001.public_policy": {
        "en": {
            "title": "S3 bucket policy: open to everyone",
            "what": "The bucket policy allows anyone ('*') without conditions",
            "fix": "Restrict the Principal or add a Condition; keep Block Public Access enabled",
        },
        "es": {
            "title": "Política de bucket S3: abierta a todos",
            "what": "La política del bucket permite a cualquiera ('*') sin condiciones",
            "fix": "Restringe el Principal o agrega una Condition; mantén Block Public Access activado",
        },
    },
    "GD-002.open_port": {
        "en": {
            "title": "Port {ports} is open to the internet",
            "what": "Port {ports} ({protocol}) accepts traffic from {cidr}",
            "fix": "Restrict the source to your own IP or to another security group",
        },
        "es": {
            "title": "El puerto {ports} está abierto a internet",
            "what": "El puerto {ports} ({protocol}) acepta tráfico desde {cidr}",
            "fix": "Limita el origen a tu propia IP o a otro grupo de seguridad",
        },
    },
    "GD-002.all_traffic": {
        "en": {
            "title": "All ports are open to the internet",
            "what": "Every port accepts traffic from {cidr}",
            "fix": "Open only the ports you need, and restrict the source to your own IP",
        },
        "es": {
            "title": "Todos los puertos están abiertos a internet",
            "what": "Todos los puertos aceptan tráfico desde {cidr}",
            "fix": "Abre solo los puertos que necesitas y limita el origen a tu propia IP",
        },
    },
    "GD-003.full_wildcard": {
        "en": {
            "title": "IAM policy allows all actions on all resources",
            "what": "The policy allows Action '*' on Resource '*'",
            "fix": "Grant only the actions and resources that are needed",
        },
        "es": {
            "title": "La política IAM permite todas las acciones sobre todos los recursos",
            "what": "La política permite Action '*' sobre Resource '*'",
            "fix": "Concede solo las acciones y los recursos que hacen falta",
        },
    },
    "GD-003.action_wildcard": {
        "en": {
            "title": "IAM policy allows all actions ('*')",
            "what": "The policy allows Action '*' on a limited set of resources",
            "fix": "List the specific actions that are needed",
        },
        "es": {
            "title": "La política IAM permite todas las acciones ('*')",
            "what": "La política permite Action '*' sobre un conjunto limitado de recursos",
            "fix": "Enumera las acciones concretas que hacen falta",
        },
    },
    "GD-003.service_wildcard": {
        "en": {
            "title": "IAM policy allows '{action}' on all resources",
            "what": "The policy allows '{action}' on Resource '*'",
            "fix": "Grant only the specific actions needed, on specific resources",
        },
        "es": {
            "title": "La política IAM permite '{action}' sobre todos los recursos",
            "what": "La política permite '{action}' sobre Resource '*'",
            "fix": "Concede solo las acciones concretas que hacen falta, sobre recursos concretos",
        },
    },
    "GD-004.running_cost": {
        "en": {
            "title": "{label}: charges 24 hours a day",
            "what": "Charges ~USD {cost_text}/month even if nobody uses it",
            "fix": "{fix_en}",
        },
        "es": {
            "title": "{label}: cobra las 24 horas",
            "what": "Cobra ~USD {cost_text}/mes aunque nadie lo use",
            "fix": "{fix_es}",
        },
    },
    "GD-004.cost_unknown": {
        "en": {
            "title": "{label}: charges while running (cost not estimated)",
            "what": "Charges while it is running; cost not estimated",
            "fix": "{fix_en}",
        },
        "es": {
            "title": "{label}: cobra mientras está encendido (costo no estimado)",
            "what": "Cobra mientras está encendido; costo no estimado",
            "fix": "{fix_es}",
        },
    },
    "GD-005.remove_delete": {
        "en": {
            "title": "{label} will be removed and its data deleted",
            "what": "**It will be removed and its data will be deleted**",
            "fix": "Keep the resource, or set DeletionPolicy to Retain or Snapshot before removing it",
        },
        "es": {
            "title": "{label} será eliminado y sus datos se borrarán",
            "what": "**Se eliminará y se borrarán sus datos**",
            "fix": "Conserva el recurso, o usa DeletionPolicy Retain o Snapshot antes de eliminarlo",
        },
    },
    "GD-005.replace_delete": {
        "en": {
            "title": "{label} will be replaced and its data deleted",
            "what": "**It will be replaced and its data will be deleted**",
            "fix": "Change the property that forces the replacement, or use `RETAIN` and a snapshot",
        },
        "es": {
            "title": "{label} será reemplazado y sus datos se borrarán",
            "what": "**Se reemplazará y se borrarán sus datos**",
            "fix": "Cambia la propiedad que fuerza el reemplazo, o usa `RETAIN` y un snapshot",
        },
    },
    "GD-005.conditional": {
        "en": {
            "title": "{label} may be replaced and its data deleted",
            "what": "**It may be replaced, and its data deleted**",
            "fix": "Check which property forces the replacement and avoid changing it",
        },
        "es": {
            "title": "{label} podría ser reemplazado y sus datos borrarse",
            "what": "**Podría reemplazarse y borrarse sus datos**",
            "fix": "Revisa qué propiedad fuerza el reemplazo y evita cambiarla",
        },
    },
    "GD-005.data_kept": {
        "en": {
            "title": "{label} will be removed or replaced, but its data is kept",
            "what": "It will be removed or replaced; the data is kept (Retain/Snapshot)",
            "fix": "Make sure the retained resource or the snapshot is managed afterwards",
        },
        "es": {
            "title": "{label} será eliminado o reemplazado, pero sus datos se conservan",
            "what": "Se eliminará o reemplazará; los datos se conservan (Retain/Snapshot)",
            "fix": "Asegúrate de gestionar después el recurso retenido o el snapshot",
        },
    },
}


class _SafeDict(dict):
    def __missing__(self, key: str) -> str:
        return ""


def short_type(resource_type: str) -> str:
    """AWS::RDS::DBInstance -> RDS (second segment only)."""
    parts = resource_type.split("::")
    return parts[1] if len(parts) > 2 else resource_type


def format_usd(value: float) -> str:
    return f"{value:g}"


def _args(finding: Any) -> dict[str, Any]:
    args: dict[str, Any] = {"label": short_type(finding.type)}
    args.update(finding.evidence)
    args.update(finding.params)
    estimated = finding.estimated_monthly_usd
    cost_text = ""
    if estimated is not None:
        cost_text = format_usd(estimated)
        maximum = finding.evidence.get("max_monthly_usd")
        if maximum is not None and maximum != estimated:
            cost_text = f"{format_usd(estimated)}–{format_usd(maximum)}"
    args["cost_text"] = cost_text
    return args


def text(lang: str, key: str, part: str, finding: Any) -> str:
    """part: title | what | fix."""
    lang = lang if lang in SUPPORTED_LANGS else DEFAULT_LANG
    template = MESSAGES[key][lang][part].replace("`", "\x60")
    return template.format_map(_SafeDict(_args(finding)))
