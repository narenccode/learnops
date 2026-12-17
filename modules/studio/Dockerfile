# Course Studio: one image for the web service and the build worker (compose.yaml picks the command).
# Build from the repository root:  docker build -f modules/studio/Dockerfile .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY modules/studio/studio ./studio
# Shared libraries the web service imports at start-up.
COPY libs/gateway_session ./gateway_session
# A save checks its CSRF token and Origin with the gateway's own function (SEC-09). Importing it loads the whole
# `lti` package, so all of libs/lti is copied. The audit entry of a save is written by libs/audit_log (OPS-06).
COPY libs/lti ./lti
COPY libs/audit_log ./audit_log
# Shared libraries the module imports (storage adapter, FR-S-02, and the key rules it uses, C-06).
COPY libs/media_storage ./media_storage
COPY libs/media_paths ./media_paths
# The package store and the zip import check a package against B1 with `contracts`. That library looks
# for the schemas two folders above its own file, which is /contracts here (as in the Video image).
COPY libs/contracts ./contracts
COPY contracts /contracts

# Not root: the services need no privileges.
RUN useradd --system --no-create-home studio
USER studio

EXPOSE 8000
# --no-access-log: uvicorn's own access line prints the raw path and query string (a token could be in it)
# and is not JSON. The app writes its own access line instead (studio/web.py, PRD OPS-04).
CMD ["uvicorn", "studio.web:create_app", "--factory", "--no-access-log", "--host", "0.0.0.0", "--port", "8000"]
