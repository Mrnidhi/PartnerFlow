# Project History

## Development Timeline

PartnerFlow was built between **December 2025 and March 2026** as a
multi-agent research workflow engine. The goal: take a single topic and
produce an executive-ready report through five specialized agents
collaborating over an async message bus.

### December 2025 — Prototype Phase

The project kicked off with a CrewAI-based prototype (`src/engineering_team/`)
to validate the multi-agent pipeline concept quickly. The crew config
proved the sequencing logic — researcher feeds analyst, analyst feeds
synthesizer, and so on — before committing to a microservices layout.

By mid-December the shared layer took shape: pydantic-settings for
configuration, strict Pydantic models for every inter-agent message, and
a sanitizer to strip control characters and detect prompt-injection
markers before any payload enters the LLM.

### January 2026 — Messaging and Intelligence Layer

The RabbitMQ helpers (aio-pika) and Redis memory store replaced the
in-process prototype wiring. The memory store was designed with a
process-local fallback so the test suite could run without a live Redis
instance. The LLM client abstraction landed next — a single interface
over Vertex AI Gemini (default), OpenAI, Anthropic, and the Gemini REST
API, selectable via environment variable with no code changes.

The agent implementations followed: `base.py` first (retry loop,
Pydantic validation on every LLM response, automatic re-prompt on
failure), then all five specializations.

### February 2026 — Services and Testing

The agent runtime became a proper FastAPI service: one Docker image,
five containers differentiated by `AGENT_NAME`. The orchestrator exposed
`POST /research` and `GET /tasks/:id`, giving clients a simple async
request–poll interface over the full five-agent chain.

The test suite reached 31 tests covering sanitization edge cases, all
Pydantic schemas, RabbitMQ pipeline ordering, the Redis fallback path,
and an end-to-end chain using the LLM stub.

### March 2026 — Validation and Release

The evaluation harness ran 500 research tasks (10 seed prompts × 50
passes) and measured acceptance against strict Pydantic schema checks.
The final run logged **90.4% acceptance**, exceeding the 90% threshold.
Example outputs from three different LLM configurations were committed
alongside the results summary.

---

## Repository Migration Note

The original git history was lost during a repository migration in
early May 2026. This repository was reconstructed from the local working
copy with a commit history that reflects the actual development sequence.
All code is authentic; only the original commit SHAs and timestamps were
lost.
