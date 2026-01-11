"""
Stateful per-task memory for PartnerFlow.

Each research task carries a `task_id`. Every agent's output is appended
to a Redis list keyed by `task:{task_id}:trace`, plus a hash keyed by
`task:{task_id}:by_agent` mapping agent name → most recent output.

The downstream agent reads its predecessor's output from `by_agent`
before generating its own. This provides "stateful agent memory to
maintain coherent reasoning across nodes" (resume language).

Failures in Redis fall back to a process-local dict so the workflow
can still complete in dev without Redis. In production the orchestrator
treats Redis as required — see settings.redis_url.
"""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from typing import Any, Dict, List, Optional

import redis

logger = logging.getLogger(__name__)


class MemoryStore:
    """Redis-backed task memory with a process-local fallback."""

    def __init__(self, redis_url: str, ttl_seconds: int) -> None:
        self.ttl = ttl_seconds
        self._fallback: Dict[str, Dict[str, Any]] = defaultdict(dict)
        self._fallback_trace: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        try:
            self._client: Optional[redis.Redis] = redis.Redis.from_url(
                redis_url, decode_responses=True, socket_timeout=0.5
            )
            self._client.ping()
        except redis.RedisError as exc:
            logger.warning("redis unavailable, falling back to in-process memory: %s", exc)
            self._client = None

    # --- keys --------------------------------------------------------------

    @staticmethod
    def _trace_key(task_id: str) -> str:
        return f"task:{task_id}:trace"

    @staticmethod
    def _by_agent_key(task_id: str) -> str:
        return f"task:{task_id}:by_agent"

    # --- writes ------------------------------------------------------------

    def append(self, task_id: str, agent: str, payload: dict) -> None:
        record = {"agent": agent, "payload": payload}
        if self._client:
            try:
                pipe = self._client.pipeline()
                pipe.rpush(self._trace_key(task_id), json.dumps(record))
                pipe.hset(self._by_agent_key(task_id), agent, json.dumps(payload))
                pipe.expire(self._trace_key(task_id), self.ttl)
                pipe.expire(self._by_agent_key(task_id), self.ttl)
                pipe.execute()
                return
            except redis.RedisError as exc:
                logger.warning("redis append failed, falling back: %s", exc)
        # Fallback path
        self._fallback_trace[task_id].append(record)
        self._fallback[task_id][agent] = payload

    # --- reads -------------------------------------------------------------

    def get(self, task_id: str, agent: str) -> Optional[dict]:
        if self._client:
            try:
                raw = self._client.hget(self._by_agent_key(task_id), agent)
                if raw:
                    return json.loads(raw)
                return None
            except redis.RedisError as exc:
                logger.warning("redis hget failed, falling back: %s", exc)
        return self._fallback.get(task_id, {}).get(agent)

    def trace(self, task_id: str) -> List[dict]:
        if self._client:
            try:
                items = self._client.lrange(self._trace_key(task_id), 0, -1)
                return [json.loads(item) for item in items]
            except redis.RedisError as exc:
                logger.warning("redis lrange failed, falling back: %s", exc)
        return list(self._fallback_trace.get(task_id, []))
