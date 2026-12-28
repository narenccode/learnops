# The LTI gateway (libs/lti/gateway; PRD SEC-01, B3).
# Build from the repository root:  docker build -f libs/lti/Dockerfile .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY libs/lti ./lti
# The course-link writer (decision 0015 item 5) looks the course up through this client.
COPY libs/moodle_ws ./moodle_ws

# Not root: the service needs no privileges.
RUN useradd --system --no-create-home --user-group learnops
USER learnops

# Loopback only: the reverse proxy on the same machine serves HTTPS, and only its forwarded headers
# are believed. --no-access-log: the raw query string of a login can identify a person (OPS-04).
# One worker: sessions are in memory until the PostgreSQL store is connected.
CMD ["uvicorn", "--factory", "lti.gateway.app:app_from_env", "--no-access-log", "--host", "127.0.0.1", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "127.0.0.1"]
