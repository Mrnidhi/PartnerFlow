FROM python:3.11-slim

WORKDIR /workspace

# Install runtime deps
COPY services/agent_runtime/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# Copy the shared library + agent runtime sources
COPY services/shared /workspace/services/shared
COPY services/agent_runtime /workspace/services/agent_runtime

ENV PYTHONPATH=/workspace
EXPOSE 8000

CMD ["uvicorn", "services.agent_runtime.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
