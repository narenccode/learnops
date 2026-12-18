# 0031. Video: the lab speech candidate (whisper.cpp server)

**Date:** 2026-12-18
**Status:** **Proposed.** Nothing is installed or downloaded. The guide approves, because a new tool is his (CLAUDE.md section 8).
**Number:** 0031 (0030 is the last number on `main`).
**Requirements:** PRD B5.4, C-10, C-11, C-12, FR-V-04, G-6, G-7; decision 0002 section 8 point 4 and question 7
**Contracts touched:** none.

## Context

The lab has no speech endpoint (decision 0002 section 3). On 18 December 2026 the guide answered on issue #112 that I may set up a
Whisper-family candidate on the `tools` VM, on three conditions: a decision record first (engine, version, licence, where the
weights come from); a container reachable only from the Video containers, with a CPU and memory limit; and that I report what I
**measure**, not what the README says. This record is that first condition. It follows the rule of decision 0002 section 8 point 4:
the engine is a candidate, not a choice, and the lab endpoint's engine stays the guide's decision.

## Proposal

Run **`whisper-server`** from the [whisper.cpp](https://github.com/ggml-org/whisper.cpp) project, built from the source at the tag
below, unmodified, in a Docker container on the `tools` VM.

| | |
|---|---|
| Engine | whisper.cpp, `examples/server` (`whisper-server`) |
| Version | tag `v1.9.6` (published 2026-11-23), commit `00c1630c14fc8fc187aa4c5ae3975d81ac2e6517` |
| Licence of the engine | MIT ("Copyright (c) 2023-2026 The ggml authors"), read from `LICENSE` at the tag on 2026-12-18 |
| Weights, first run | `ggml-small.en.bin` (English only, 466 MiB, 487,614,201 bytes by the Hugging Face file list on 2026-12-18) |
| Weights, only if the 30-minute budget (G-7) holds | `ggml-medium.en.bin` (1.5 GiB). No other model without a new approval. |
| Where the weights come from | <https://huggingface.co/ggerganov/whisper.cpp>, the repository that the project's own `models/README.md` names. One download, on the `tools` VM, by the team. |
| Licence of the weights | MIT. OpenAI's README says "Whisper's code and model weights are released under the MIT License" (`openai/whisper`, read 2026-12-18); the Hugging Face metadata of `ggerganov/whisper.cpp` also says MIT. I read the model card again at the moment of download and record it here. |
| Language | `en` (B5.4 call is `transcribe(audio_path, language="en")`) |

**Why this engine first.** It is MIT, it has a stable tagged release, it has an HTTP server in the project itself, and the server
returns word times in `verbose_json` (`segment["words"]` in `examples/server/server.cpp`). The other candidate in decision 0002,
faster-whisper through `speaches`, has only release candidates (v0.9.0-rc.3, 2025-12-27); it stays a fallback and needs its own record
and approval before anything is installed.

**How it runs.**
- Image built from the tag with **our own small Dockerfile** in `modules/video` (a later PR), not the project's `main.Dockerfile`:
  that one downloads a model during the build and installs Ubuntu's `ffmpeg` package, which is a GPL build (decision 0026). Ours
  builds only the server, installs no `ffmpeg`, and does not use the server's `--convert` option. Video's own LGPL ffmpeg (0026)
  makes the 16 kHz mono WAV first.
- The weights are a read-only volume. The container runs as a normal user (not root), with a read-only root filesystem if it works.
- No published port. It joins a Compose network that only the Video worker uses. This matters because the server has a `/load` request that
  loads a model file from a path, and its README warns to run it in a sandbox and not with administrator rights.
- A CPU and memory limit in Compose, so the other services keep working. **Proposed:** at most half of the VM's cores, and a memory
  limit set from the model size; the numbers are written here after I read the VM's hardware (not recorded yet).
- Audio stays on the `tools` VM (decision 0011); nothing goes to a hosted service.

**How Video reaches it.** `SPEECH_PROVIDER=local` and `SPEECH_LOCAL_URL` in `.env` (a Compose service name, never a public address).
The transport that calls `POST /inference` and turns the answer into the B5.4 transcript is a separate PR in `libs/model_interface`,
which Grading owns, so Harshitha reviews it. Until it exists the speech interface refuses `local`, as it does today.

## What was checked, and how

All on 2026-12-18, from the project pages, without downloading any model or image:
- `LICENSE` of whisper.cpp at the tag `v1.9.6`: MIT.
- The tag's commit, and `.devops/main.Dockerfile` at the tag (base `ubuntu:22.04`; downloads `base.en` during the build; installs
  Ubuntu's `ffmpeg`; entry point `bash -c`). This is why we do not use it as it is.
- `examples/server/README.md` and `server.cpp` at `main`: `/inference`, `/load`, `verbose_json`, word list, `--convert` needs ffmpeg,
  the warning about uploads and privileges. (I read the version on the default branch; I re-read it at the tag before building.)
- `models/README.md` at the tag: the model table with SHA-1 values (`small.en`: `db8a495a91d927739e50b3fc1cc4c6b8f6c2d022`).
- Hugging Face file list for `ggerganov/whisper.cpp`: file names and sizes.

## Not checked or not known yet

- The VM's cores, memory, disk and GPU: not recorded in the repository; I read them and add them here before the first run.
- Licences of everything inside the build image (Ubuntu 22.04 packages, the compiler). They are build tools and are not shipped in a
  release; I list them from the image before I ask for the licence reading, as 0026 did.
- Whether the server keeps or logs any audio, and its largest accepted upload: read from the running container and entered in the
  data map. The 97-minute WAV is about 187 MB (5,832.58 s at 32,000 bytes a second), so the limit matters.
- The weights' own hash: the SHA-1 above is compared after download, and the SHA-256 I compute is recorded here.
- Voice-activity detection (`--vad`) needs another model file; it is **not used** in the first run. If I test it, I read that file's
  licence first and ask again.
- Behaviour on a 90-minute recording: nothing is claimed until measured.

## What I will measure and report (not from the README)

Model, engine and version; protocol; word timestamps (yes or no, with a sample); accepted audio formats; the file-size limit;
time and peak memory for the 97-minute joined B8.5 file, with the settings used; repeated or dropped text and drift of word times;
then the WER baseline on the B8.5 lectures by decision 0002 section 7.7 (needs the `official-v1` normaliser PR first). If a run is
too slow to finish, I say so and it goes into the Release 3 waiver. Nothing is measured on fakes.

## Questions for the guide

1. Do you approve whisper.cpp `v1.9.6` as the first candidate, with `small.en` and, if the time budget holds, `medium.en`?
2. Do you approve downloading those weights from the Hugging Face repository named above, once, on the `tools` VM?
3. Do you approve building the server from the tag in a container with our own Dockerfile (the build runs in a container; no
   package is installed on the host)?

## Undo

`docker compose rm -sf video-speech`, remove the weights volume, and remove the `SPEECH_*` lines from `.env`. The Video pipeline then
behaves as today (the speech step refuses `local` until a service exists).
