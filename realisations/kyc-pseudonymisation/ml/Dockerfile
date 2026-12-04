FROM python:3.11-slim

WORKDIR /app

# Modèles hors image (montés en lecture seule) : RapidOCR dans data/modeles/rapidocr, GLiNER2-PII dans data/modeles/hf ;
# Hugging Face hors ligne (backlog 46) ; tables chiffrées dans un volume séparé
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app \
    PORT=8010 \
    HF_HOME=/app/data/modeles/hf \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    KYC_TABLES_DIR=/app/tables

# curl : healthcheck ; libgl1 / libglib2.0-0 : OpenCV (RapidOCR)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Torch CPU en premier : évite l'installation de la version CUDA par dépendance transitive (gliner2)
RUN pip install --no-cache-dir torch==2.11.0 --index-url https://download.pytorch.org/whl/cpu

COPY ml/requirements.txt ./ml/requirements.txt
RUN pip install --no-cache-dir -r ml/requirements.txt

COPY ml/ ./ml/

RUN mkdir -p /app/tables /app/data/modeles

# Clé de la table (KYC_CLE_TABLE) et modèles : jamais dans l'image (env_file et volumes)

EXPOSE 8010

CMD ["uvicorn", "ml.main:app", "--host", "0.0.0.0", "--port", "8010"]
