FROM python:3.11-slim

WORKDIR /workspace

COPY services/orchestrator/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY services/shared /workspace/services/shared
COPY services/orchestrator /workspace/services/orchestrator

ENV PYTHONPATH=/workspace
EXPOSE 8000

CMD ["uvicorn", "services.orchestrator.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
