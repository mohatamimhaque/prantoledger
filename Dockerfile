FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY app /app/app
COPY README.md /app/README.md

# Create directory for SQLite db and set permissions
RUN mkdir -p /app/data && chmod 700 /app/data

EXPOSE 8080

ENV PORT=8080
ENV HOST=0.0.0.0
ENV AUDIT_DB_PATH=/app/data/auditor.db

CMD ["sh", "-c", "uvicorn app.main:app --host $HOST --port $PORT"]
