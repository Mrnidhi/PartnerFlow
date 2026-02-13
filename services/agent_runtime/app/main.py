"""
FastAPI app for an individual agent service.

The agent identity is selected by the env var PARTNERFLOW_AGENT_NAME.
A single Docker image runs all five agent services — docker-compose
sets a different value per container. The container also starts a
background RabbitMQ consumer task that pulls from `q.<agent>` and
forwards results to `q.<next-agent>`.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from services.shared.output_schemas import AgentMessage, AgentName
from services.shared.settings import settings

from .agents import AGENT_HANDLERS

logger = logging.getLogger("partnerflow.agent")


def _agent_name() -> AgentName:
    try:
        return AgentName(settings.agent_name)
    except ValueError as exc:
        raise RuntimeError(
            f"PARTNERFLOW_AGENT_NAME='{settings.agent_name}' is not one of: "
            + ", ".join(a.value for a in AgentName)
        ) from exc


def _handler_for(agent: AgentName):
    handler = AGENT_HANDLERS.get(agent)
    if handler is None:
        raise RuntimeError(f"no handler registered for {agent}")
    return handler


async def _async_handler(message: AgentMessage):
    """Wrap the sync handler so the consumer can await it."""
    handler = _handler_for(_agent_name())
    return await asyncio.to_thread(handler, message)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Spin up the consumer in the background; cancel cleanly on shutdown."""
    from services.shared.mq import consume

    agent = _agent_name()
    logger.info("starting consumer for agent %s", agent.value)
    task = asyncio.create_task(
        consume(
            url=settings.rabbitmq_url,
            agent=agent,
            handler=_async_handler,
            prefix=settings.queue_prefix,
        )
    )
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title=f"PartnerFlow agent: {settings.agent_name}", lifespan=lifespan)


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok", "agent": settings.agent_name}


@app.post("/agent/run")
def run_agent_endpoint(message: AgentMessage) -> dict:
    """Synchronous endpoint useful for tests and ad-hoc runs without RabbitMQ."""
    handler = _handler_for(_agent_name())
    return handler(message).model_dump()
