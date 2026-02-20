"""
Orchestrator — entry point for PartnerFlow.

POST /research { "topic": "..." } — kicks off a new task, returns the task_id.
GET  /tasks/{id} — returns the trace + the final report (if any).
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from services.shared.memory import MemoryStore
from services.shared.mq import publish_first
from services.shared.output_schemas import AgentMessage, AgentName
from services.shared.settings import settings

logger = logging.getLogger("partnerflow.orchestrator")

app = FastAPI(title="PartnerFlow orchestrator")
memory = MemoryStore(redis_url=settings.redis_url, ttl_seconds=settings.memory_ttl_seconds)


class ResearchRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=500)
    extra_context: str = ""


class ResearchAck(BaseModel):
    task_id: str
    queued_to: str


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@app.post("/research", response_model=ResearchAck)
async def submit_research(req: ResearchRequest) -> ResearchAck:
    task_id = str(uuid.uuid4())
    payload: dict[str, Any] = {"topic": req.topic, "extra_context": req.extra_context}
    message = AgentMessage(
        task_id=task_id,
        agent=AgentName.RESEARCHER,
        payload=payload,
    )
    try:
        await publish_first(settings.rabbitmq_url, message, prefix=settings.queue_prefix)
    except Exception as exc:  # noqa: BLE001
        logger.exception("failed to publish to broker")
        raise HTTPException(status_code=503, detail=f"broker unavailable: {exc}")
    return ResearchAck(task_id=task_id, queued_to=f"{settings.queue_prefix}.researcher")


@app.get("/tasks/{task_id}")
def get_task(task_id: str) -> dict:
    trace = memory.trace(task_id)
    if not trace:
        raise HTTPException(status_code=404, detail="unknown task_id (or no progress yet)")
    by_agent = {entry["agent"]: entry["payload"] for entry in trace}
    final = by_agent.get(AgentName.REPORTER.value)
    return {
        "task_id": task_id,
        "trace": trace,
        "by_agent": by_agent,
        "final_report": final,
        "complete": final is not None,
    }
