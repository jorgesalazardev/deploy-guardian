"""Interruptor para apagar la IA sin redesplegar (variable de entorno o parámetro SSM)."""

from __future__ import annotations

import logging
import time
from typing import Any, Protocol

logger = logging.getLogger("guardian.switch")


class AiSwitch(Protocol):
    def __call__(self) -> bool: ...


class EnvSwitch:
    def __init__(self, value: str = "true") -> None:
        self._enabled = value.strip().lower() == "true"

    def __call__(self) -> bool:
        return self._enabled


class SsmSwitch:
    """Reads an SSM parameter ('true' / 'false'); cached for a few seconds. Fails closed."""

    def __init__(self, parameter_name: str, client: Any | None = None, cache_seconds: int = 30) -> None:
        self._name = parameter_name
        self._client = client
        self._cache_seconds = cache_seconds
        self._cached: tuple[float, bool] | None = None

    def __call__(self) -> bool:
        now = time.monotonic()
        if self._cached and now - self._cached[0] < self._cache_seconds:
            return self._cached[1]
        try:
            if self._client is None:
                import boto3  # lazy import

                self._client = boto3.client("ssm")
            value = self._client.get_parameter(Name=self._name)["Parameter"]["Value"]
            enabled = value.strip().lower() == "true"
        except Exception as exc:
            logger.warning("could not read the AI switch: %s", type(exc).__name__)
            enabled = False
        self._cached = (now, enabled)
        return enabled
