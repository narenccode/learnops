# Video: one image for the web service and the worker (compose.yaml picks the command).
# Build from the repository root:  docker build -f modules/video/Dockerfile .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY modules/video/video ./video
# Shared libraries the module imports (storage adapter, FR-V-12, and the key rules it uses, C-08).
COPY libs/media_storage ./media_storage
COPY libs/media_paths ./media_paths
COPY libs/audit_log ./audit_log
COPY libs/lti_session ./lti_session

# Not root: the services need no privileges.
RUN useradd --system --no-create-home --user-group learnops
USER learnops

EXPOSE 8000
# --no-access-log: uvicorn's own access line prints the raw path and query string (a token could be in it)
# and is not JSON. The app writes its own access line instead (video/web.py, PRD OPS-04).
CMD ["uvicorn", "video.web:create_app", "--factory", "--no-access-log", "--host", "0.0.0.0", "--port", "8000"]
