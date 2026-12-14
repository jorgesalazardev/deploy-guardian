import pytest

from guardian.quota import DynamoDbQuotaStore, InMemoryQuotaStore


def test_in_memory_counts_per_day():
    store = InMemoryQuotaStore()
    assert [store.try_consume("d1", 2) for _ in range(3)] == [True, True, False]
    assert store.try_consume("d2", 2) is True


class FakeDynamo:
    def __init__(self, error=None):
        self.calls, self._error = [], error

    def update_item(self, **kwargs):
        self.calls.append(kwargs)
        if self._error:
            raise self._error


class ConditionalFailed(Exception):
    response = {"Error": {"Code": "ConditionalCheckFailedException"}}


def test_dynamodb_uses_an_atomic_conditional_update():
    client = FakeDynamo()
    assert DynamoDbQuotaStore("quota", client).try_consume("2026-12-13", 150) is True
    call = client.calls[0]
    assert call["TableName"] == "quota"
    assert call["Key"] == {"pk": {"S": "2026-12-13"}}
    assert "attribute_not_exists" in call["ConditionExpression"]
    assert call["ExpressionAttributeValues"][":cap"] == {"N": "150"}


def test_dynamodb_returns_false_when_the_cap_is_reached():
    assert DynamoDbQuotaStore("quota", FakeDynamo(ConditionalFailed())).try_consume("d", 1) is False


def test_dynamodb_other_errors_propagate():
    with pytest.raises(RuntimeError):
        DynamoDbQuotaStore("quota", FakeDynamo(RuntimeError("boom"))).try_consume("d", 1)
