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

# ffmpeg: the pinned LGPL static build of decision 0026 (accepted for the lab and the test data only),
# unmodified, started as a separate program and never linked. The build stage only downloads the file,
# checks its SHA-256 and takes out ffmpeg, ffprobe and the licence text. Never the rolling "latest" build.
# The release has no source archive; if this image is ever handed to someone, the LGPL conditions need the
# source (decision 0026, "Where the source is"), and the H.264 patent point is open for real learners.
# `-bookworm` selects the Debian Bookworm variant on purpose (a Bookworm-specific tag, not an immutable pin: the tag
# still moves with Python and Debian updates). The plain `python:3.12-slim` now has OpenSSL 3.5, whose larger TLS start
# was dropped on the lab network (handshake timeouts in `pip` and in the ffmpeg download); OpenSSL 3.0 worked.
FROM python:3.12-slim-bookworm AS ffmpeg
ARG FFMPEG_URL=https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-11-30-12-45/ffmpeg-n8.1.3-1018-g945159fc5b-linux64-lgpl-8.1.tar.xz
ARG FFMPEG_SHA256=254dbd9798cfd2248168239121a3385f06c6d41919051ebe11a5317c2ac2af5e
COPY modules/video/docker/fetch_ffmpeg.py /fetch_ffmpeg.py
RUN FFMPEG_URL="$FFMPEG_URL" FFMPEG_SHA256="$FFMPEG_SHA256" FFMPEG_OUT=/out python /fetch_ffmpeg.py \
    && chmod 0755 /out/bin/ffmpeg /out/bin/ffprobe

FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY modules/video/video ./video
# Shared libraries the module imports (storage adapter, FR-V-12, and the key rules it uses, C-08).
COPY libs/media_storage ./media_storage
COPY libs/media_paths ./media_paths
COPY libs/audit_log ./audit_log
# The .h5p writer of the checkpoint questions (FR-V-14).
COPY libs/h5p ./h5p
# The job steps (OPS-10) also need the model and speech interfaces (AI calls go only through them), the
# contract checks, and the schemas those two read. The libraries look for the schemas two folders above
# their own file, which is /contracts here.
COPY libs/model_interface ./model_interface
COPY libs/contracts ./contracts
COPY contracts /contracts
# The session client of a tool behind the gateway (SEC-02), and the gateway's CSRF check (SEC-09).
COPY libs/gateway_session ./gateway_session
COPY libs/lti ./lti
# The pages' security headers (SEC-05), shared with Grading.
COPY libs/page_server ./page_server

# ffmpeg and ffprobe (the LGPL build) and its licence text, and where the pipeline finds them. libopenh264 is
# the H.264 encoder of that build (the transcode step refuses to run without FFMPEG_H264_ENCODER).
COPY --from=ffmpeg /out/bin/ffmpeg /out/bin/ffprobe /usr/local/bin/
COPY --from=ffmpeg /out/LICENSE.txt /usr/share/doc/video-ffmpeg/LICENSE.txt
ENV FFMPEG_PATH=/usr/local/bin/ffmpeg FFPROBE_PATH=/usr/local/bin/ffprobe FFMPEG_H264_ENCODER=libopenh264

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
