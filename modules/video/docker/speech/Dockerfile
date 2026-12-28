# Lab speech candidate (decision 0031): the whisper.cpp HTTP server, built from the pinned tag, with no ffmpeg
# and no model inside. NOT VERIFIED: this file has not been built yet (gate 1 to 3 of decision 0031 come first).
# Build from this folder:  docker build -t learnops-video-speech modules/video/docker/speech
# Why our own file and not the project's `.devops/main.Dockerfile`: that one downloads a model during the build and
# installs Ubuntu's GPL `ffmpeg` (decision 0026). Here the weights are a read-only volume and the server's `--convert`
# option (which needs ffmpeg) is never used: Video makes the 16 kHz mono WAV itself.
FROM ubuntu:22.04 AS build
ARG WHISPER_COMMIT=96ec4d9823e9d0211944172da35f9f29134af990
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential cmake git ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
# `v1.9.6` is an annotated tag: its own object id differs from the commit it points to. Fetch the commit and stop
# if what was checked out is not that commit.
RUN git init -q . \
    && git remote add origin https://github.com/ggml-org/whisper.cpp.git \
    && git fetch -q --depth 1 origin "$WHISPER_COMMIT" \
    && git checkout -q FETCH_HEAD \
    && test "$(git rev-parse HEAD)" = "$WHISPER_COMMIT"
# Static build of the server only: no shared libraries to copy, no tests, no other examples.
RUN cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF \
        -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_EXAMPLES=ON \
    && cmake --build build --target whisper-server -j"$(nproc)"

FROM ubuntu:22.04
# libgomp1: the OpenMP runtime the static build still needs. bash: the Compose health check opens a TCP
# connection with it (`/dev/tcp`); the base image has it already, and it is named here so that the
# dependency is written down and does not depend on the base image. Nothing else is installed.
RUN apt-get update \
    && apt-get install -y --no-install-recommends bash libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin speech
COPY --from=build /src/build/bin/whisper-server /usr/local/bin/whisper-server
COPY --from=build /src/LICENSE /usr/share/doc/whisper-cpp/LICENSE
USER 10001:10001
# 0.0.0.0 on purpose: inside the container the Video worker can reach it only this way. The server has no
# login, so the protection is the internal Compose network (decision 0031, "Network boundary"), never a published port.
# The model path and the thread count come from the Compose file as arguments.
EXPOSE 8080
ENTRYPOINT ["whisper-server", "--host", "0.0.0.0", "--port", "8080"]
