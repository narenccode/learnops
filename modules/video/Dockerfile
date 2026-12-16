# Video: one image for the web service and the worker (compose.yaml picks the command).
# Build from the repository root:  docker build -f modules/video/Dockerfile .
# The pages are built in their own stage, so the final image holds only the built files, not Node.
FROM node:22-slim AS pages
WORKDIR /pages
COPY modules/video/frontend/package.json modules/video/frontend/package-lock.json ./
# Exactly what the lock file says, and no install scripts of any package.
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY modules/video/frontend ./
RUN npm run build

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
# The job steps (OPS-10) also need the model and speech interfaces (AI calls go only through them), the
# contract checks, and the schemas those two read. The libraries look for the schemas two folders above
# their own file, which is /contracts here. ffmpeg is not in the image: its build is not approved (Q10).
COPY libs/model_interface ./model_interface
COPY libs/contracts ./contracts
COPY contracts /contracts
# The session client of a tool behind the gateway (SEC-02), and the gateway's CSRF check (SEC-09).
COPY libs/gateway_session ./gateway_session
COPY libs/lti ./lti

# The built pages, which video-web serves at /app/ (VIDEO_STATIC_DIR).
COPY --from=pages /pages/dist /srv/video-pages
ENV VIDEO_STATIC_DIR=/srv/video-pages

# Not root: the services need no privileges.
RUN useradd --system --no-create-home --user-group learnops
USER learnops

EXPOSE 8000
# --no-access-log: uvicorn's own access line prints the raw path and query string (a token could be in it)
# and is not JSON. The app writes its own access line instead (video/web.py, PRD OPS-04).
CMD ["uvicorn", "video.web:create_app", "--factory", "--no-access-log", "--host", "0.0.0.0", "--port", "8000"]
