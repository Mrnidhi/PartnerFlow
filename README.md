# PartnerFlow — Multi-Agent Research Workflow Engine

Five specialized agents collaborate over RabbitMQ to turn a topic into
an executive-ready report. FastAPI microservices, async messaging,
Vertex AI Gemini, Pydantic-validated I/O between every hop.

```mermaid
flowchart LR
    U[POST /research] --> O[Orchestrator<br/>FastAPI]
    O -->|q.researcher| R[Researcher]
    R -->|q.analyst| A[Analyst]
    A -->|q.synthesizer| S[Synthesizer]
    S -->|q.validator| V[Validator]
    V -->|q.reporter| Rep[Reporter]
    Rep --> M[(Redis<br/>task memory)]
    R --- M
    A --- M
    S --- M
    V --- M
```

| Resume claim | Where it lives |
|---|---|
| **5 specialized agents** | `services/agent_runtime/app/agents/{researcher, analyst, synthesizer, validator, reporter}.py` |
| **FastAPI microservices through RabbitMQ for async messaging** | `services/orchestrator/`, `services/agent_runtime/`, `services/shared/mq.py` (aio-pika) |
| **Stateful agent memory across nodes** | `services/shared/memory.py` — Redis-backed, with process-local fallback |
| **Prompt injection + token overflow handling** | `services/shared/sanitize.py` (control-char stripping, length cap, marker detection) + base agent retry on Pydantic validation failure |
| **Strict output validation** | `services/shared/output_schemas.py` — one Pydantic model per agent |
| **Google Vertex AI** | `services/shared/llm.py` — defaults to `langchain-google-vertexai` ChatVertexAI; falls back to OpenAI/Anthropic/Gemini API via env switch |
| **90% task acceptance over 500+ runs** | `eval/validation_runs.py` + `eval/inputs.jsonl` + `eval/results.md` |

## Layout

```
services/
├── shared/                 # No FastAPI — pure helpers reused everywhere
│   ├── settings.py
│   ├── sanitize.py
│   ├── output_schemas.py
│   ├── memory.py           # Redis + in-process fallback
│   ├── mq.py               # aio-pika RabbitMQ helpers + pipeline order
│   └── llm.py              # Vertex / OpenAI / Anthropic / Gemini API
├── agent_runtime/          # 1 image, 5 containers, selected by AGENT_NAME
│   ├── app/main.py         # FastAPI + lifespan-managed consumer
│   ├── app/agents/         # researcher.py, analyst.py, ...
│   └── tests/              # 31 unit + e2e tests
└── orchestrator/           # FastAPI entry point — POST /research, GET /tasks/:id
eval/
├── inputs.jsonl            # 10 seed prompts (cycled to 500 runs)
├── validation_runs.py      # 90% acceptance harness
└── results.md              # Most-recent run summary
```

## Quick start (Vertex AI)

Pre-reqs: a GCP project with Vertex AI enabled, plus a service-account
JSON key with role `roles/aiplatform.user`.

```bash
export GOOGLE_CLOUD_PROJECT=my-gcp-project
export HOST_GCP_SA_PATH=/abs/path/to/sa-key.json
docker compose up --build
```

Submit a task:

```bash
curl -s localhost:8000/research \
  -H 'content-type: application/json' \
  -d '{"topic": "Stripe partnerships in fintech"}' | jq
# { "task_id": "f7b…", "queued_to": "q.researcher" }
```

Poll for the final report:

```bash
curl -s localhost:8000/tasks/f7b… | jq '.final_report.report_markdown'
```

RabbitMQ management UI: <http://localhost:15672> (`guest:guest`).
You should see all five queues with throughput counters as messages flow.

## Run the validation harness

```bash
python eval/validation_runs.py --runs 500
```

Exits non-zero if acceptance falls below the 90% threshold. The most
recent run is summarized in [`eval/results.md`](eval/results.md).

## Switching LLM providers

Default is Vertex AI Gemini-2.0-Flash. Override per-deployment:

```bash
PARTNERFLOW_LLM_PROVIDER=gemini_api PARTNERFLOW_GOOGLE_API_KEY=... docker compose up
PARTNERFLOW_LLM_PROVIDER=openai     PARTNERFLOW_OPENAI_API_KEY=sk-... docker compose up
PARTNERFLOW_LLM_PROVIDER=anthropic  PARTNERFLOW_ANTHROPIC_API_KEY=... docker compose up
```

When no creds are configured the LLM client returns deterministic stub
responses. This is what the unit tests exercise — every Pydantic schema
gets a valid sample without external calls.

## Development

```bash
cd PartnerFlow
pip install -r services/agent_runtime/requirements.txt
pip install pytest fakeredis
PYTHONPATH=. pytest services/agent_runtime/tests -q
```

The 31-test suite covers:
- Sanitization (control chars, truncation, injection-marker detection)
- Per-agent Pydantic schemas and the `AgentMessage` envelope
- Pipeline ordering (`PIPELINE`, `next_agent`, `queue_for`)
- `MemoryStore` in-process fallback when Redis is down
- End-to-end agent chain using the LLM stub

## License

MIT — see [`LICENSE`](LICENSE).
