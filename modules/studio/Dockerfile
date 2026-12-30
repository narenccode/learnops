# Course Studio: one image for the web service and the build worker (compose.yaml picks the command).
# Build from the repository root:  docker build -f modules/studio/Dockerfile .
# The pages are built in their own stage, so the final image holds only the built files, not Node.
FROM node:22-slim AS pages
WORKDIR /pages
COPY modules/studio/frontend/package.json modules/studio/frontend/package-lock.json ./
# Exactly what the lock file says, and no install scripts of any package.
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY modules/studio/frontend ./
RUN npm run build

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
# The security headers of the pages at /app/ (SEC-05), as in the Video image.
COPY libs/page_server ./page_server
# The package store and the zip import check a package against B1 with `contracts`. That library looks
# for the schemas two folders above its own file, which is /contracts here (as in the Video image).
COPY libs/contracts ./contracts
# The checker's rules, run by the worker on a stored version (FR-S-03; design item 10).
COPY libs/course_rules ./course_rules
COPY contracts /contracts
# The model interface and its prompts: the practice step registers three tasks (FR-S-12, design 15.3).
# The prompts are in the library, so this one line carries them.
COPY libs/model_interface ./model_interface

# The built pages, which studio-web serves at /app/ (STUDIO_STATIC_DIR).
COPY --from=pages /pages/dist /srv/studio-pages
ENV STUDIO_STATIC_DIR=/srv/studio-pages

# Not root: the services need no privileges.
RUN useradd --system --no-create-home studio \
    && mkdir -p /srv/learnops-studio && chown studio /srv/learnops-studio
USER studio

EXPOSE 8000
# --no-access-log: uvicorn's own access line prints the raw path and query string (a token could be in it)
# and is not JSON. The app writes its own access line instead (studio/web.py, PRD OPS-04).
CMD ["uvicorn", "studio.web:create_app", "--factory", "--no-access-log", "--host", "0.0.0.0", "--port", "8000"]
