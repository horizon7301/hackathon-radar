FROM python:3.12-slim

WORKDIR /app

# Install runtime dependencies
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .

# Copy example config as fallback
COPY config.example.yaml ./

ENV PYTHONUNBUFFERED=1

# Default: run every 60 minutes in daemon mode (override with `--once` for cron)
ENTRYPOINT ["hackathon-radar"]
CMD ["--interval", "3600"]
