# AgentLens Backend — Local Development
# Runs FastAPI with hot-reload. Includes Tesseract OCR and Playwright/Chromium.
# Source code is bind-mounted via docker-compose, so edits appear instantly.

FROM python:3.12-slim

# System dependencies:
#   - tesseract-ocr: OCR for ground truth document parsing
#   - curl: healthchecks
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies through company JFrog registry.
# JFROG_USER and JFROG_TOKEN are passed as build args from .env via docker-compose.
ARG JFROG_USER
ARG JFROG_TOKEN
COPY requirements.txt .
RUN pip install --no-cache-dir \
    --index-url "https://${JFROG_USER}:${JFROG_TOKEN}@artifacts.platform.q4inc.com/artifactory/api/pypi/pypi-capital-connect-platform-virtual/simple" \
    -r requirements.txt

# Install Playwright Chromium with its OS-level dependencies
# --with-deps handles libnss3, libatk, etc. automatically
RUN playwright install --with-deps chromium

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
