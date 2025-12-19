"""
Pydantic models for every agent's output.

Every agent in PartnerFlow returns a strictly-typed JSON object so the
next agent in the chain receives well-formed input. This module defines
those schemas plus a small helper that re-tries once with a "please
return valid JSON" suffix when validation fails.
"""

from __future__ import annotations

import json
import logging
from enum import Enum
from typing import List, Optional, Type, TypeVar

from pydantic import BaseModel, Field, ValidationError

logger = logging.getLogger(__name__)


class AgentName(str, Enum):
    RESEARCHER = "researcher"
    ANALYST = "analyst"
    SYNTHESIZER = "synthesizer"
    VALIDATOR = "validator"
    REPORTER = "reporter"


# --- Per-agent output schemas ----------------------------------------------


class ResearcherOutput(BaseModel):
    """Raw findings + citations gathered for a topic."""

    topic: str
    findings: List[str] = Field(default_factory=list, max_length=20)
    citations: List[str] = Field(default_factory=list, max_length=20)


class AnalystOutput(BaseModel):
    """Structured insights extracted from research findings."""

    insights: List[str] = Field(default_factory=list, max_length=10)
    risks: List[str] = Field(default_factory=list, max_length=10)
    opportunities: List[str] = Field(default_factory=list, max_length=10)


class SynthesizerOutput(BaseModel):
    """Synthesized narrative tying together insights, risks, opportunities."""

    summary: str
    key_points: List[str] = Field(default_factory=list, max_length=10)


class ValidatorOutput(BaseModel):
    """Validator decision on whether the synthesized output is acceptable."""

    accepted: bool
    score: float = Field(ge=0.0, le=1.0)
    reasons: List[str] = Field(default_factory=list, max_length=10)


class ReporterOutput(BaseModel):
    """Final markdown-formatted report for delivery."""

    report_markdown: str
    word_count: int = Field(ge=0)


# --- Envelope -----------------------------------------------------------------


class AgentMessage(BaseModel):
    """The envelope that flows over RabbitMQ between agents."""

    task_id: str
    agent: AgentName
    payload: dict
    injection_markers: List[str] = Field(default_factory=list)
    error: Optional[str] = None


SCHEMA_BY_AGENT: dict[AgentName, Type[BaseModel]] = {
    AgentName.RESEARCHER: ResearcherOutput,
    AgentName.ANALYST: AnalystOutput,
    AgentName.SYNTHESIZER: SynthesizerOutput,
    AgentName.VALIDATOR: ValidatorOutput,
    AgentName.REPORTER: ReporterOutput,
}


# --- Validation helper --------------------------------------------------------


T = TypeVar("T", bound=BaseModel)


def parse_strict(raw: str, schema: Type[T]) -> T:
    """Parse JSON text into a Pydantic model, raising on failure."""
    data = json.loads(raw)
    return schema.model_validate(data)


def try_parse(raw: str, schema: Type[T]) -> Optional[T]:
    """Best-effort parse — returns None on any error."""
    try:
        return parse_strict(raw, schema)
    except (json.JSONDecodeError, ValidationError) as exc:
        logger.debug("validation failed: %s", exc)
        return None
