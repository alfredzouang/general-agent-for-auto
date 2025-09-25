# syntax=docker/dockerfile:1

# Use a slim Python base image
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Install system dependencies if needed for scientific libs (optional, manylinux wheels often suffice)
# RUN apt-get update && apt-get install -y --no-install-recommends \
#     build-essential \
#     && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . /app

# Default port for the FastAPI app
ENV PORT=8000
EXPOSE 8000

# Run with uvicorn (api:app defined in api.py)
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
