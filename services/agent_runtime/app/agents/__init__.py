"""Per-agent prompts + payload builders."""

from typing import Dict

from services.shared.output_schemas import AgentName

from . import analyst, reporter, researcher, synthesizer, validator

AGENT_HANDLERS: Dict[AgentName, "callable"] = {
    AgentName.RESEARCHER: researcher.handle,
    AgentName.ANALYST: analyst.handle,
    AgentName.SYNTHESIZER: synthesizer.handle,
    AgentName.VALIDATOR: validator.handle,
    AgentName.REPORTER: reporter.handle,
}
