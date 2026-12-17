FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app

# Tesseract + pack français ; libgl1 / libglib2.0-0 requis par OpenCV (docTR, PaddleOCR)
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-fra \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Torch CUDA 12.8 en premier (RTX 5060) — évite une réinstallation par dépendances transitives
RUN pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cu128

COPY scripts/requirements.txt ./scripts/requirements.txt
RUN pip install --no-cache-dir -r scripts/requirements.txt

# Code copié pour une image autonome ; en exploration, scripts/ est monté par docker-compose (pas de rebuild)
COPY scripts/ ./scripts/

CMD ["python", "scripts/explore_kyc.py", "--help"]
