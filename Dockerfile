FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for layer caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY config/ ./config/
COPY src/ ./src/
COPY .env.example .env

# Create data directories
RUN mkdir -p /data/chroma_db /data/bm25_index /data/codebases

EXPOSE 8000 8001

CMD ["python", "-m", "src.api.fastapi_app"]
