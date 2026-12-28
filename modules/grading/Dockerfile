# Grading: one image for the web service and the workers (compose.yaml picks the command).
# Build from the repository root:  docker build -f modules/grading/Dockerfile .
# The review pages (FR-G-05) are built in their own stage, so the final image holds only the built files, not Node.
FROM node:22-slim AS pages
WORKDIR /pages
COPY modules/grading/frontend/package.json modules/grading/frontend/package-lock.json ./
# Exactly what the lock file says, and no install scripts of any package.
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY modules/grading/frontend ./
RUN npm run build

# `-bookworm` on purpose, as in Video: the plain `python:3.12-slim` has OpenSSL 3.5, whose larger TLS start was
# dropped on the lab network (handshake timeouts); OpenSSL 3.0 worked.
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# The package, with its prompt files (grading/prompts).
COPY modules/grading/grading ./grading
# Shared libraries the module imports: Moodle web services (B4), the model interface (all AI calls go
# through it, PRD A7 rule 6), the contract checks and the schemas they read (two folders above their own
# file, which is /contracts here), the audit log (OPS-06), the gateway session client and the CSRF check
# (SEC-02, SEC-09), and the pages' security headers (SEC-05).
COPY libs/moodle_ws ./moodle_ws
COPY libs/model_interface ./model_interface
COPY libs/contracts ./contracts
COPY contracts /contracts
COPY libs/audit_log ./audit_log
COPY libs/gateway_session ./gateway_session
COPY libs/lti ./lti
COPY libs/page_server ./page_server
# The built review pages, which grading-web serves at /app/ (GRADING_STATIC_DIR).
COPY --from=pages /pages/dist /srv/grading-pages
ENV GRADING_STATIC_DIR=/srv/grading-pages

# Not root: the services need no privileges.
RUN useradd --system --no-create-home --user-group learnops
USER learnops

EXPOSE 8030
# `python -m grading.web` serves on GRADING_WEB_PORT (8030 by default; compose.yaml leaves it at that inside
# the container) and writes its own JSON access line, never the raw query string (PRD OPS-04).
CMD ["python", "-m", "grading.web"]
