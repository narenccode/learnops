# Lab model candidate (decision 0032): the llama.cpp HTTP server (`llama-server`), built from the pinned commit of the
# tag v1.2.0, with no model inside and no web app. The first lab build (2026-12-19, decision 0032, "Build check") reported
# the pinned commit but also showed that the default build downloads an unpinned prebuilt web UI; that is switched off
# below (LLAMA_USE_PREBUILT_UI=OFF). The rebuild passed on the lab (no download, 0 assets). NOT VERIFIED: the running container and the three gates.
# Build from this folder:  docker build -t learnops-video-model modules/video/docker/model
# Why our own file and not the project's `.devops/cpu.Dockerfile`: that one also builds the web chat app with Node and
# npm packages, which we do not need and which would need a licence check (C-11). Here only the server is built, and the
# weights are a read-only volume (modules/video/docker/model/fetch_weights.py puts them there).
FROM ubuntu:22.04 AS build
ARG LLAMA_COMMIT=7b923e60af99239b876f33c192b736623ab573cf
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential cmake git ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
# `v1.2.0` is an annotated tag: its own object id differs from the commit it points to. Fetch the commit and stop
# if what was checked out is not that commit.
RUN git init -q . \
    && git remote add origin https://github.com/ggml-org/llama.cpp.git \
    && git fetch -q --depth 1 origin "$LLAMA_COMMIT" \
    && git checkout -q FETCH_HEAD \
    && test "$(git rev-parse HEAD)" = "$LLAMA_COMMIT"
# Static build of the server only: no tests, no examples, no network client in the server (LLAMA_CURL=OFF). No web app:
# LLAMA_BUILD_UI=OFF means "do not build the UI from source with Node", but at this commit the server always links a UI
# library, and with LLAMA_USE_PREBUILT_UI on (the default) the build downloads an unpinned "latest" archive from Hugging
# Face and embeds it (seen in the first lab build). LLAMA_USE_PREBUILT_UI=OFF forbids that download; the rebuild
# showed the server then builds with an empty UI table ("embedded 0 assets"). The CPU instructions are those of the machine that builds it:
# build on the VM that runs it.
RUN cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF \
        -DLLAMA_BUILD_UI=OFF -DLLAMA_USE_PREBUILT_UI=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_CURL=OFF \
    && cmake --build build --target llama-server -j"$(nproc)"

FROM ubuntu:22.04
# libgomp1: the OpenMP runtime the static build still needs. bash: the Compose health check opens a TCP connection
# with it (`/dev/tcp`); the base image has it already, and it is named here so that the dependency is written down.
# Nothing else is installed.
RUN apt-get update \
    && apt-get install -y --no-install-recommends bash libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin model
COPY --from=build /src/build/bin/llama-server /usr/local/bin/llama-server
COPY --from=build /src/LICENSE /usr/share/doc/llama-cpp/LICENSE
USER 10001:10001
# 0.0.0.0 on purpose: inside the container the Video worker can reach it only this way. The server has no login (no
# --api-key, decision 0032), so the protection is the internal Compose network, never a published port. The model path,
# thread count, context size and the other options come from the Compose file as arguments.
EXPOSE 8080
ENTRYPOINT ["llama-server", "--host", "0.0.0.0", "--port", "8080"]
