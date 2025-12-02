FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    postgresql-client \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy project files
COPY pyproject.toml ./
COPY src/ ./src/

# Install Python dependencies
RUN pip install --no-cache-dir -e .

# Expose port for FastAPI
EXPOSE 8000

# Run the connector service
CMD ["uvicorn", "src.connector.main:app", "--host", "0.0.0.0", "--port", "8000"]
