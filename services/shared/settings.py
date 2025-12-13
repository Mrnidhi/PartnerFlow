"""
Centralised PartnerFlow configuration. Every value can be overridden
with an environment variable.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class LLMProvider(str, Enum):
    VERTEX = "vertex"
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GEMINI_API = "gemini_api"  # Public Gemini API (free tier)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PARTNERFLOW_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- LLM ---------------------------------------------------------
    llm_provider: LLMProvider = LLMProvider.VERTEX
    llm_model: str = "gemini-2.0-flash"
    llm_temperature: float = 0.3
    llm_max_tokens: int = 1024

    # Vertex AI
    google_cloud_project: Optional[str] = None
    google_cloud_region: str = "us-central1"
    google_application_credentials: Optional[str] = None  # Path to SA JSON

    # Other providers (used when llm_provider is set to one of these)
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    google_api_key: Optional[str] = None  # for GEMINI_API public endpoint

    # --- Messaging ---------------------------------------------------
    rabbitmq_url: str = "amqp://guest:guest@localhost:5672/"
    queue_prefix: str = "q"  # prefix for queues; result is q.researcher, q.analyst, ...

    # --- Memory ------------------------------------------------------
    redis_url: str = "redis://localhost:6379/0"
    memory_ttl_seconds: int = 24 * 60 * 60

    # --- Safety ------------------------------------------------------
    max_input_chars: int = 8000
    max_output_chars: int = 4000

    # --- Process -----------------------------------------------------
    agent_name: str = "researcher"  # set per container in docker-compose
    api_port: int = 8000


settings = Settings()
