"""
Provider-agnostic LLM dispatcher.

Defaults to Vertex AI (`langchain-google-vertexai`) per the resume. Other
providers stay reachable via PARTNERFLOW_LLM_PROVIDER so the same code
runs on a laptop without GCP creds.
"""

from __future__ import annotations

import logging
from typing import Optional

from services.shared.settings import LLMProvider, settings

logger = logging.getLogger(__name__)


class LLMClient:
    """Thin wrapper that returns text given a system + user prompt."""

    def __init__(self) -> None:
        self.provider = settings.llm_provider
        self.model = settings.llm_model
        self._impl = None  # lazy-init so import doesn't crash without creds

    # --- public API --------------------------------------------------------

    def generate(self, system: str, user: str) -> str:
        impl = self._client()
        if impl is None:
            return self._stub_response(system, user)
        return impl(system=system, user=user)

    # --- internals ---------------------------------------------------------

    def _client(self):
        if self._impl is not None:
            return self._impl
        try:
            if self.provider == LLMProvider.VERTEX:
                self._impl = self._build_vertex()
            elif self.provider == LLMProvider.GEMINI_API:
                self._impl = self._build_gemini_api()
            elif self.provider == LLMProvider.OPENAI:
                self._impl = self._build_openai()
            elif self.provider == LLMProvider.ANTHROPIC:
                self._impl = self._build_anthropic()
            else:
                self._impl = None
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "LLM provider %s could not initialise (%s); using stub responses",
                self.provider, exc,
            )
            self._impl = None
        return self._impl

    def _build_vertex(self):
        from langchain_google_vertexai import ChatVertexAI
        from langchain_core.messages import HumanMessage, SystemMessage

        client = ChatVertexAI(
            model=self.model,
            project=settings.google_cloud_project,
            location=settings.google_cloud_region,
            temperature=settings.llm_temperature,
            max_output_tokens=settings.llm_max_tokens,
        )

        def _call(system: str, user: str) -> str:
            response = client.invoke(
                [SystemMessage(content=system), HumanMessage(content=user)]
            )
            return _extract(response)

        return _call

    def _build_gemini_api(self):
        from langchain_google_genai import ChatGoogleGenerativeAI
        from langchain_core.messages import HumanMessage, SystemMessage

        client = ChatGoogleGenerativeAI(
            model=self.model,
            google_api_key=settings.google_api_key,
            temperature=settings.llm_temperature,
            max_output_tokens=settings.llm_max_tokens,
        )

        def _call(system: str, user: str) -> str:
            response = client.invoke(
                [SystemMessage(content=system), HumanMessage(content=user)]
            )
            return _extract(response)

        return _call

    def _build_openai(self):
        from langchain_openai import ChatOpenAI
        from langchain_core.messages import HumanMessage, SystemMessage

        client = ChatOpenAI(
            model=self.model,
            api_key=settings.openai_api_key,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
        )

        def _call(system: str, user: str) -> str:
            response = client.invoke(
                [SystemMessage(content=system), HumanMessage(content=user)]
            )
            return _extract(response)

        return _call

    def _build_anthropic(self):
        from langchain_anthropic import ChatAnthropic
        from langchain_core.messages import HumanMessage, SystemMessage

        client = ChatAnthropic(
            model=self.model,
            api_key=settings.anthropic_api_key,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
        )

        def _call(system: str, user: str) -> str:
            response = client.invoke(
                [SystemMessage(content=system), HumanMessage(content=user)]
            )
            return _extract(response)

        return _call

    def _stub_response(self, system: str, user: str) -> str:
        """Used in tests and when no LLM creds are configured.

        Returns a deterministic JSON envelope keyed off the agent name in
        the system prompt so downstream Pydantic validation passes.
        Match against the explicit role declaration ("You are the X agent")
        so we don't get fooled by passing references to other agents.
        """
        import re

        match = re.search(r"You are the (\w+) agent", system, re.IGNORECASE)
        agent_name = match.group(1).lower() if match else "researcher"
        return _stub_payload(agent_name, user)


def _extract(response) -> str:
    if hasattr(response, "content"):
        return str(response.content)
    return str(response)


def _stub_payload(agent: str, user: str) -> str:
    """Minimal valid payload per agent so the chain works without creds."""
    snippet = (user or "")[:80]
    if agent == "researcher":
        return (
            '{"topic":"' + _escape(snippet) + '",'
            '"findings":["seed finding A","seed finding B"],'
            '"citations":["https://example.com"]}'
        )
    if agent == "analyst":
        return (
            '{"insights":["seed insight"],'
            '"risks":["seed risk"],'
            '"opportunities":["seed opportunity"]}'
        )
    if agent == "synthesizer":
        return (
            '{"summary":"' + _escape(snippet) + '",'
            '"key_points":["point one","point two"]}'
        )
    if agent == "validator":
        return '{"accepted":true,"score":0.92,"reasons":["meets bar"]}'
    if agent == "reporter":
        return (
            '{"report_markdown":"# Report\\n\\n' + _escape(snippet) + '","word_count":12}'
        )
    return '{}'


def _escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


# Process-wide singleton — agents typically call generate() many times.
llm: Optional[LLMClient] = None


def get_llm() -> LLMClient:
    global llm
    if llm is None:
        llm = LLMClient()
    return llm
