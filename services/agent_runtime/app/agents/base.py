"""
Common scaffolding shared by every agent handler.

Each agent runs the same five-step recipe:
  1. Read its predecessor's output from MemoryStore.
  2. Build a prompt that combines the static system prompt with the
     prior agent's structured output.
  3. Invoke the LLM via shared.llm.LLMClient.
  4. Validate the response against the agent's Pydantic schema; one
     retry with a "please respond with valid JSON" hint is allowed.
  5. Persist the validated output back into MemoryStore.

The actual per-agent system prompts live in researcher.py, analyst.py, etc.
"""

from __future__ import annotations

import json
import logging
from typing import Optional, Type

from pydantic import BaseModel

from services.shared.llm import get_llm
from services.shared.memory import MemoryStore
from services.shared.output_schemas import (
    AgentMessage,
    AgentName,
    SCHEMA_BY_AGENT,
    try_parse,
)
from services.shared.sanitize import sanitize
from services.shared.settings import settings

logger = logging.getLogger(__name__)


_RETRY_HINT = (
    "\n\nThe previous response could not be parsed as JSON. "
    "Reply with a single valid JSON object matching the requested schema "
    "and nothing else — no preamble, no closing remarks, no code fences."
)


def _store() -> MemoryStore:
    if not hasattr(_store, "_singleton"):
        _store._singleton = MemoryStore(  # type: ignore[attr-defined]
            redis_url=settings.redis_url,
            ttl_seconds=settings.memory_ttl_seconds,
        )
    return _store._singleton  # type: ignore[attr-defined]


def _read_predecessor(task_id: str, current: AgentName) -> Optional[dict]:
    """Return the structured output of the agent immediately upstream."""
    from services.shared.mq import PIPELINE  # local import avoids cycle

    idx = PIPELINE.index(current)
    if idx == 0:
        return None
    return _store().get(task_id, PIPELINE[idx - 1].value)


def run_agent(
    inbound: AgentMessage,
    *,
    name: AgentName,
    system_prompt: str,
    schema: Type[BaseModel],
) -> AgentMessage:
    """The shared agent step. Returns a forward-ready AgentMessage."""

    user_text = json.dumps(inbound.payload, default=str)
    user_text, markers = sanitize(user_text, settings.max_input_chars)

    predecessor = _read_predecessor(inbound.task_id, name)
    upstream_block = (
        f"\n\nPredecessor agent output:\n{json.dumps(predecessor, indent=2)}"
        if predecessor is not None
        else ""
    )

    composed = user_text + upstream_block
    raw = get_llm().generate(system=system_prompt, user=composed)
    parsed = try_parse(raw, schema)

    if parsed is None:
        logger.warning("agent %s: first parse failed; retrying once", name.value)
        raw = get_llm().generate(system=system_prompt + _RETRY_HINT, user=composed)
        parsed = try_parse(raw, schema)

    if parsed is None:
        # Final fallback: persist the validation failure into the trace.
        return AgentMessage(
            task_id=inbound.task_id,
            agent=name,
            payload={"error": "validation_failed", "raw": raw[: settings.max_output_chars]},
            injection_markers=markers,
            error="validation_failed",
        )

    payload = parsed.model_dump()
    _store().append(inbound.task_id, name.value, payload)

    return AgentMessage(
        task_id=inbound.task_id,
        agent=name,
        payload=payload,
        injection_markers=markers,
    )


def schema_for(name: AgentName) -> Type[BaseModel]:
    return SCHEMA_BY_AGENT[name]
