"""Composición: elige adaptadores según las variables de entorno."""

from __future__ import annotations

from collections.abc import Mapping

from guardian.explain import DEFAULT_MODEL_ID, BedrockExplainer, Explainer, GuardedExplainer, NullExplainer
from guardian.handler import GuardianApp
from guardian.quota import DynamoDbQuotaStore, InMemoryQuotaStore
from guardian.switch import EnvSwitch, SsmSwitch


def build_explainer(env: Mapping[str, str]) -> Explainer:
    """GUARDIAN_AI_MODE=bedrock enables Nova Lite; anything else keeps the AI off."""
    if env.get("GUARDIAN_AI_MODE", "off").lower() != "bedrock":
        return NullExplainer("disabled")
    quota = DynamoDbQuotaStore(env["QUOTA_TABLE"]) if env.get("QUOTA_TABLE") else InMemoryQuotaStore()
    switch = (
        SsmSwitch(env["AI_ENABLED_PARAM"]) if env.get("AI_ENABLED_PARAM") else EnvSwitch(env.get("AI_ENABLED", "true"))
    )
    bedrock = BedrockExplainer(
        model_id=env.get("MODEL_ID", DEFAULT_MODEL_ID),
        region=env.get("BEDROCK_REGION", env.get("AWS_REGION", "us-east-2")),
    )
    return GuardedExplainer(bedrock, quota, switch, daily_cap=int(env.get("DAILY_AI_CAP", "150")))


def build_app(env: Mapping[str, str]) -> GuardianApp:
    return GuardianApp(build_explainer(env), repo_url=env.get("GUARDIAN_REPO_URL"))
