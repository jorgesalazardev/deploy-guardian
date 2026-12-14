"""Puerto QuotaStore: contador diario de explicaciones de IA."""

from __future__ import annotations

import threading
import time
from typing import Any, Protocol


class QuotaStore(Protocol):
    def try_consume(self, day: str, cap: int) -> bool:
        """Count one use for the day. False if the cap was already reached."""
        ...


class InMemoryQuotaStore:
    """For tests and local runs. It resets when the process restarts."""

    def __init__(self) -> None:
        self._counts: dict[str, int] = {}
        self._lock = threading.Lock()

    def try_consume(self, day: str, cap: int) -> bool:
        with self._lock:
            used = self._counts.get(day, 0)
            if used >= cap:
                return False
            self._counts[day] = used + 1
            return True


class DynamoDbQuotaStore:
    """One item per day, with an atomic conditional counter. Needs table key 'pk' (string)."""

    TTL_SECONDS = 3 * 24 * 3600

    def __init__(self, table_name: str, client: Any | None = None) -> None:
        self._table = table_name
        self._client = client

    def _dynamodb(self) -> Any:
        if self._client is None:
            import boto3  # lazy import

            self._client = boto3.client("dynamodb")
        return self._client

    def try_consume(self, day: str, cap: int) -> bool:
        try:
            self._dynamodb().update_item(
                TableName=self._table,
                Key={"pk": {"S": day}},
                UpdateExpression="SET expires_at = :ttl ADD #count :one",
                ConditionExpression="attribute_not_exists(#count) OR #count < :cap",
                ExpressionAttributeNames={"#count": "count"},
                ExpressionAttributeValues={
                    ":one": {"N": "1"},
                    ":cap": {"N": str(cap)},
                    ":ttl": {"N": str(int(time.time()) + self.TTL_SECONDS)},
                },
            )
            return True
        except Exception as exc:
            if getattr(exc, "response", {}).get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                return False
            raise
