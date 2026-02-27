"""Unit tests for the per-agent Pydantic schemas."""

from services.shared.output_schemas import (
    AgentMessage,
    AgentName,
    AnalystOutput,
    ResearcherOutput,
    SynthesizerOutput,
    ValidatorOutput,
    parse_strict,
    try_parse,
)


class TestPerAgentSchemas:
    def test_researcher_minimal(self):
        out = ResearcherOutput.model_validate(
            {"topic": "AI agents", "findings": ["a", "b"], "citations": ["https://x"]}
        )
        assert out.topic == "AI agents"

    def test_analyst_caps_max_length(self):
        out = AnalystOutput.model_validate(
            {"insights": [str(i) for i in range(5)], "risks": [], "opportunities": []}
        )
        assert len(out.insights) == 5

    def test_validator_score_range(self):
        ok = ValidatorOutput.model_validate({"accepted": True, "score": 0.8, "reasons": []})
        assert ok.score == 0.8

    def test_validator_score_out_of_range_rejects(self):
        assert try_parse('{"accepted": true, "score": 1.5}', ValidatorOutput) is None


class TestStrictParse:
    def test_valid_payload_parses(self):
        raw = '{"summary": "hi", "key_points": ["a", "b"]}'
        out = parse_strict(raw, SynthesizerOutput)
        assert out.summary == "hi"
        assert out.key_points == ["a", "b"]

    def test_invalid_json_raises(self):
        try:
            parse_strict("not json", SynthesizerOutput)
        except Exception as exc:
            assert "json" in str(exc).lower() or "expecting" in str(exc).lower()
        else:
            raise AssertionError("expected raise")


class TestAgentMessage:
    def test_envelope_round_trip(self):
        m = AgentMessage(
            task_id="t1",
            agent=AgentName.RESEARCHER,
            payload={"x": 1},
        )
        as_json = m.model_dump_json()
        rebuilt = AgentMessage.model_validate_json(as_json)
        assert rebuilt.task_id == "t1"
        assert rebuilt.agent == AgentName.RESEARCHER
        assert rebuilt.payload == {"x": 1}
