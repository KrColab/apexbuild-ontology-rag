# syntax=docker/dockerfile:1
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    OLLAMA_HOST=http://host.docker.internal:11434

WORKDIR /app

# Create a dedicated non-root user and group
RUN groupadd --system appuser && useradd --system --gid appuser --home-dir /app appuser

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=appuser:appuser ontology_parser.py rag_engine.py server.py ./
COPY --chown=appuser:appuser ontology/ ./ontology/
COPY --chown=appuser:appuser PDF/ ./PDF/
COPY --chown=appuser:appuser frontend/ ./frontend/

RUN chown appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)" || exit 1

CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000"]
