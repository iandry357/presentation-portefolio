FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app

COPY pipeline/requirements.txt ./pipeline/requirements.txt
RUN pip install --no-cache-dir -r pipeline/requirements.txt

# Code copié dans l'image (rebuild après modification) ; data/ et pipeline/annotations/ sont montés par docker-compose
COPY pipeline/ ./pipeline/
COPY ml/taxonomie/ ./ml/taxonomie/
COPY scripts/aide_annotation_xfund.py scripts/annoter_llm.py ./scripts/

CMD ["python", "pipeline/orchestrator.py", "--help"]
