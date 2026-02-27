"""Tests for the in-process fallback path of MemoryStore."""

import pytest

from services.shared.memory import MemoryStore


@pytest.fixture
def store(monkeypatch):
    """Force the redis path to fail so we exercise the local fallback."""
    import redis

    def boom(*args, **kwargs):
        raise redis.ConnectionError("simulated outage")

    monkeypatch.setattr(redis.Redis, "from_url", staticmethod(boom))
    return MemoryStore(redis_url="redis://invalid", ttl_seconds=60)


class TestMemoryFallback:
    def test_get_unknown_returns_none(self, store):
        assert store.get("task1", "researcher") is None

    def test_append_then_get_round_trip(self, store):
        store.append("task1", "researcher", {"topic": "x", "findings": []})
        assert store.get("task1", "researcher") == {"topic": "x", "findings": []}

    def test_trace_returns_in_order(self, store):
        store.append("task1", "researcher", {"step": 1})
        store.append("task1", "analyst", {"step": 2})
        trace = store.trace("task1")
        assert [t["agent"] for t in trace] == ["researcher", "analyst"]

    def test_isolation_between_tasks(self, store):
        store.append("task1", "researcher", {"x": 1})
        store.append("task2", "researcher", {"x": 2})
        assert store.get("task1", "researcher") == {"x": 1}
        assert store.get("task2", "researcher") == {"x": 2}
