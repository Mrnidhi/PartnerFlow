"""Tests for services.shared.mq pipeline ordering helpers."""

from services.shared.mq import PIPELINE, next_agent, queue_for
from services.shared.output_schemas import AgentName


class TestPipelineOrdering:
    def test_pipeline_starts_with_researcher_ends_with_reporter(self):
        assert PIPELINE[0] == AgentName.RESEARCHER
        assert PIPELINE[-1] == AgentName.REPORTER

    def test_pipeline_has_five_stages(self):
        assert len(PIPELINE) == 5
        assert AgentName.VALIDATOR in PIPELINE

    def test_next_agent_walks_in_order(self):
        assert next_agent(AgentName.RESEARCHER) == AgentName.ANALYST
        assert next_agent(AgentName.ANALYST) == AgentName.SYNTHESIZER
        assert next_agent(AgentName.SYNTHESIZER) == AgentName.VALIDATOR
        assert next_agent(AgentName.VALIDATOR) == AgentName.REPORTER

    def test_terminal_agent_has_no_next(self):
        assert next_agent(AgentName.REPORTER) is None


class TestQueueNaming:
    def test_default_prefix(self):
        assert queue_for(AgentName.RESEARCHER) == "q.researcher"

    def test_custom_prefix(self):
        assert queue_for(AgentName.ANALYST, prefix="dev") == "dev.analyst"
