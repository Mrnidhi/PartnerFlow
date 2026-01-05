"""
RabbitMQ helpers built on aio-pika.

The PartnerFlow pipeline uses one queue per agent:
  q.researcher → q.analyst → q.synthesizer → q.validator → q.reporter

The orchestrator publishes the initial AgentMessage to q.researcher.
Each agent service consumes from its own queue, runs its agent, and
publishes the result to the next queue in the chain.
"""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator, Awaitable, Callable, Optional

import aio_pika

from services.shared.output_schemas import AgentMessage, AgentName

logger = logging.getLogger(__name__)


# Static pipeline order. Changing this list re-wires the agent chain.
PIPELINE: list[AgentName] = [
    AgentName.RESEARCHER,
    AgentName.ANALYST,
    AgentName.SYNTHESIZER,
    AgentName.VALIDATOR,
    AgentName.REPORTER,
]


def queue_for(agent: AgentName, prefix: str = "q") -> str:
    return f"{prefix}.{agent.value}"


def next_agent(current: AgentName) -> Optional[AgentName]:
    """Return the next agent in the pipeline, or None if `current` is last."""
    try:
        idx = PIPELINE.index(current)
    except ValueError:
        return None
    if idx == len(PIPELINE) - 1:
        return None
    return PIPELINE[idx + 1]


@asynccontextmanager
async def connect(url: str) -> AsyncIterator[aio_pika.RobustConnection]:
    """Robust connection that survives broker restarts."""
    conn = await aio_pika.connect_robust(url)
    try:
        yield conn
    finally:
        await conn.close()


async def declare_all(channel: aio_pika.abc.AbstractChannel, prefix: str = "q") -> None:
    """Declare every queue in the pipeline as durable. Idempotent."""
    for agent in PIPELINE:
        await channel.declare_queue(queue_for(agent, prefix), durable=True)


async def publish(
    channel: aio_pika.abc.AbstractChannel,
    target: AgentName,
    message: AgentMessage,
    prefix: str = "q",
) -> None:
    body = message.model_dump_json().encode("utf-8")
    await channel.default_exchange.publish(
        aio_pika.Message(
            body=body,
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
        ),
        routing_key=queue_for(target, prefix),
    )


Handler = Callable[[AgentMessage], Awaitable[Optional[AgentMessage]]]


async def consume(
    url: str,
    agent: AgentName,
    handler: Handler,
    prefix: str = "q",
    prefetch: int = 4,
) -> None:
    """Run a consumer loop for a single agent.

    The handler receives the inbound AgentMessage and returns the message
    to forward to the next queue (or None to stop the chain). Exceptions
    inside the handler nack the message and crash the loop — let the
    container manager restart us. Better than swallowing errors.
    """
    async with connect(url) as conn:
        channel = await conn.channel()
        await channel.set_qos(prefetch_count=prefetch)
        await declare_all(channel, prefix)
        queue = await channel.get_queue(queue_for(agent, prefix))
        logger.info("consuming queue %s", queue.name)

        async with queue.iterator() as it:
            async for incoming in it:
                async with incoming.process(requeue=False):
                    try:
                        msg = AgentMessage.model_validate_json(incoming.body)
                    except Exception as exc:  # noqa: BLE001
                        logger.error("rejecting unparseable message: %s", exc)
                        continue
                    forward = await handler(msg)
                    if forward is None:
                        continue
                    nxt = next_agent(forward.agent)
                    if nxt is None:
                        logger.info(
                            "task %s reached terminal agent %s",
                            forward.task_id,
                            forward.agent.value,
                        )
                        continue
                    await publish(channel, nxt, forward, prefix=prefix)


async def publish_first(url: str, message: AgentMessage, prefix: str = "q") -> None:
    """One-shot helper used by the orchestrator to kick off a task."""
    async with connect(url) as conn:
        channel = await conn.channel()
        await declare_all(channel, prefix)
        await publish(channel, PIPELINE[0], message, prefix=prefix)
