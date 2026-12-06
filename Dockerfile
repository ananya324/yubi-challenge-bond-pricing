FROM python:3.13.1-slim

WORKDIR /app

# Test-only dependencies, fully pinned (runtime needs none).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV PYTHONPATH=/app/src \
    PYTHONHASHSEED=0 \
    PYTHONDONTWRITEBYTECODE=1

# End-to-end: sample bonds -> results table/CSV -> benchmark.
CMD ["python", "-m", "bondengine"]
