# Course Checker: one image for the web service and the check worker (compose.yaml picks the command).
# Build from the repository root:  docker build -f modules/checker/Dockerfile .
# The page is built in its own stage, so the final image holds only the built files, not Node.
FROM node:22-slim AS pages
WORKDIR /pages
COPY modules/checker/frontend/package.json modules/checker/frontend/package-lock.json ./
# Exactly what the lock file says, and no install scripts of any package.
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY modules/checker/frontend ./
RUN npm run build

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY modules/checker/checker ./checker
COPY libs/gateway_session ./gateway_session
# The upload's CSRF check is the gateway's own function; importing it loads the whole `lti` package.
COPY libs/lti ./lti
COPY libs/audit_log ./audit_log
COPY libs/page_server ./page_server
COPY libs/media_paths ./media_paths
# `contracts` looks for the schemas two folders above its own file, which is /contracts here.
COPY libs/contracts ./contracts
COPY libs/course_rules ./course_rules
COPY contracts /contracts

COPY --from=pages /pages/dist /srv/checker-pages
ENV CHECKER_STATIC_DIR=/srv/checker-pages CHECKER_UPLOAD_DIR=/srv/learnops-checker

# Not root: the services need no privileges.
RUN useradd --system --no-create-home checker \
    && mkdir -p /srv/learnops-checker && chown checker /srv/learnops-checker
USER checker

EXPOSE 8000
# --no-access-log: the app writes its own access line, without raw paths or queries (PRD OPS-04).
CMD ["uvicorn", "checker.web:create_app", "--factory", "--no-access-log", "--host", "0.0.0.0", "--port", "8000"]
