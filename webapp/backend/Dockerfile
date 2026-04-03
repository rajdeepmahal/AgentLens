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

# Install Python dependencies (cached unless requirements.txt changes)
# Mount pip.conf as a build secret to route installs through company JFrog
# registry for supply chain security scanning. NOT baked into the image.
COPY requirements.txt .
RUN --mount=type=secret,id=pipconf,target=/root/.pip/pip.conf \
    pip install --no-cache-dir -r requirements.txt

# Install Playwright Chromium with its OS-level dependencies
# --with-deps handles libnss3, libatk, etc. automatically
RUN playwright install --with-deps chromium

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
