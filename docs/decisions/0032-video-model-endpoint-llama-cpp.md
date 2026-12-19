# 0032. Video: the lab language-model endpoint (llama.cpp server, OpenAI-compatible chat)

**Date:** 2026-12-19
**Status:** **Accepted** (the peer approved and merged the pull request of this decision, #486, on 2026-12-19). The files that implement it (compose service, Dockerfile, weights fetcher) are in pull request #496; what has been built, downloaded and run on the lab is recorded below and in the evidence file, and every gate stays NOT VERIFIED until its evidence is here. **Decided by the owner (Nagashree) and the peer reviewer (Harshitha, owner of `libs/model_interface`).** It follows the same rule as decision 0031 (guide, [issue #112](https://github.com/narenccode/learnops/issues/112)): lab candidates are decided by the owner and the peer; the **production** choice and the hosted provider stay the guide's (Q19, Q67). The decision was accepted through #486; #496 only adds the files that implement it. The three gates below stay closed until their evidence is in this file.
**Scope:** the lab, and made-up test text only until all three gates are `VERIFIED`. This is an evaluation candidate, not a production workflow.
**Number:** 0032 (0031 is the last number on `main`).
**Requirements:** PRD B5.1, B5.2, B5.3, C-10, C-11, C-12, FR-M-01, FR-V-05, FR-V-06, G-7; design Q19 (the endpoint's protocol, only for the `local` provider)
**Contracts touched:** none.

**Gate status** (a gate is `VERIFIED` only when its runtime evidence is written in this file; reading the documentation is not evidence):

| Gate | Status | Stays closed until |
|---|---|---|
| 1. Resources | **NOT VERIFIED** | The VM's cores, memory and the other services' use are read again on the day of installation (the 18 December figures in decision 0031 are the starting point, not the evidence), the caps are set, and the capacity check against the speech service is recorded (section "Resource limits"). The peak memory is measured in the gate 2 run. |
| 2. Prompt and text handling, logs | **NOT VERIFIED** | The rows of section "Text handling" are confirmed on the running container with the made-up transcript, including `docker diff` and a search of the logs for words of the text. |
| 3. Network boundary | **NOT VERIFIED** | The four reachability checks have been run against the deployed Compose stack and their output is pasted here. |

**While any gate is not `VERIFIED`: no real transcript is sent to the service.** Real transcripts come only from approved B8.5 team recordings and only after the three gates. Installing and running the service on made-up text, to produce the evidence, is allowed on the same basis as decision 0031.

**Which text the evidence runs use.** A **made-up transcript** of the same size as the real one, written by a script from a fixed word list (nothing downloaded, no real speech and no real person). The 97-minute B8.5 recording is about 5,832 s; at normal speech speed that is roughly 12,000 to 15,000 words, so about 16,000 to 20,000 tokens (**estimate**; the real count is measured with the server's own token count, not guessed). The transcript has the B5.4 shape (segments with start, end and text), because that is what the Video chapters and summary tasks send.

## Context

The PRD lists a local language-model endpoint among the lab AI services ("Lab AI services"), but I know of no such endpoint running on the lab today. The `local` provider in `libs/model_interface` has no real transport: `LocalProvider` takes an injected `LocalTransport` and the module says the wire protocol is not decided (Q19). Video needs it for chapters (FR-V-05) and the summary (FR-V-06), and Grading needs it for its draft grades. This record decides the **protocol** and names **one candidate engine and one candidate model** so that the transport can be written and measured. It does not decide the production model.

## Proposal

| | |
|---|---|
| Protocol | **OpenAI-compatible Chat Completions**: `POST <MODEL_LOCAL_URL>/v1/chat/completions`, not streaming, with `response_format` set to a JSON schema. Not Ollama's own API and not llama.cpp's `/completion`. |
| Engine | llama.cpp, `llama-server` (`tools/server`), built from the source at the tag below, unmodified, in a Docker container on the `tools` VM |
| Version | tag `v1.2.0` (published 2026-12-16), **commit `7b923e60af99239b876f33c192b736623ab573cf`**. `refs/tags/v1.2.0` is an annotated tag (its own object id is `d05926e610eaa78888e7ef07e34e8c2d3faa8a6c`) that points to that commit (read with the GitHub API on 2026-12-19). After the checkout, `git rev-parse HEAD` must print the commit, not the tag object. |
| Licence of the engine | MIT (GitHub licence field of `ggml-org/llama.cpp`, 2026-12-19; the `LICENSE` text at the tag is read again when the build PR is written) |
| Model | **Qwen2.5-7B-Instruct**, GGUF, quantisation `Q4_K_M` (7.61 billion parameters, 28 layers, 4 key-value heads, context length 32,768 tokens by the model card) |
| Weights files | from <https://huggingface.co/Qwen/Qwen2.5-7B-Instruct-GGUF> (the model's own publisher; repository revision `bb5d59e06d9551d752d08b292a50eb208b07ab1f`, last modified 2024-09-20). Two files, which `llama-server` loads by the first one's name: `qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf` (3,993,201,344 bytes, SHA-256 `dfce12e3862a5283ccfb88221b48480e58745165de856439950d0f22590580db`) and `qwen2.5-7b-instruct-q4_k_m-00002-of-00002.gguf` (689,872,288 bytes, SHA-256 `539cf93f78e887edea1c04e2d7d8cdaca9d01dae9c9025bcb8accbe29df3d72a`). Sizes and SHA-256 values are as listed by the Hugging Face API on 2026-12-19. Both must match after download. Together 4,683,073,632 bytes (4.36 GiB). |
| Licence of the weights | **Apache-2.0** (`license: apache-2.0` in the model card of the GGUF repository and of `Qwen/Qwen2.5-7B-Instruct`; the repository has a `LICENSE` file of 11,343 bytes). I read the licence file itself once more at the moment of download and record the result here. C-11 allows Apache-2.0. |
| Why this model first | Apache-2.0 (the Llama community licence and the Gemma terms are, as far as I know, not OSI-approved licences, so C-11 would need the guide for them; I did not re-read them today and I did not compare other models); it is an instruction model with a chat template in the file; its context (32,768 tokens) can hold a 97-minute transcript in one call if the estimate of 16,000 to 20,000 tokens is right; and it fits the VM's memory with room to spare (section "Resource limits"). A smaller model (3B) or another family is a **fallback** and needs its own note here, decided by the owner and the peer, before it is installed. |
| Language | English (`en`) |

**Why this protocol.** The interface's `LocalTransport.complete(url, model, prompt, inputs, output_schema, timeout_s)` returns a `TransportReply(text, input_tokens, output_tokens, cost_estimate)`. The chat endpoint gives exactly those: the answer text (`choices[0].message.content`) and the token counts (`usage.prompt_tokens`, `usage.completion_tokens`). Both fields are **not read from a running server yet**: this is what the llama.cpp server README says (`tools/server/README.md` at the tag, read 2026-12-19), and the transport treats a missing `usage` as `None`, never as `0` (B5.1). `llama-server` documents `response_format` with `{"type": "json_schema", ...}` (it also accepts the OpenAI wrapper form `{"type": "json_schema", "json_schema": {"name", "strict", "schema"}}`), and the server turns the schema into a grammar, so the answer must match the shape; the interface still validates it itself and retries once (B5.2). An OpenAI-compatible protocol also keeps `hosted` and `local` close, so swapping is configuration (A9).

**What the transport sends** (written by the owner in a later PR of her own in `libs/model_interface`, reviewed by the peer; the peer offered on issue #112 to write the adapter instead, and either works, so this record fixes it: **the owner writes it and the peer reviews it**, unless both agree here to change that): the system and user messages from the versioned prompt files (B5.3), `temperature` 0, a fixed `seed`, `max_tokens`, `stream: false`, and the `response_format` above. The model name goes in the `model` field. It is one `POST`, no retry inside the transport (the interface owns the one retry), no fallback to another provider.

**How it runs.**
- Image built from the tag with **our own small Dockerfile** in `modules/video` (a later PR), not the project's `.devops` files: the project's CPU Dockerfile at the tag also builds a web chat app with Node 24 and npm packages, which we do not need and which would need a licence check (C-11). Ours builds only `llama-server`. The CMake option `LLAMA_BUILD_UI` is `OFF` by default at the tag, but whether the server target then builds without the UI assets is **not checked yet**; the build PR confirms it by building, and if it does not, this record is updated before anything else happens.
- Options: `--host 0.0.0.0` (needed inside a container; the default is `127.0.0.1`), `--port 8080`, `-t` the CPU cap, `-c` the context size (see below), `--parallel 1`, `--no-webui`, `--no-slots`, no `--metrics`, no `--props`. `--api-key` is not used: the key would sit in `.env` and in every request of the worker; the network boundary is the protection, as in 0031. The server's read and write timeout is `-to` (3,600 s by default); it is a **socket** timeout, not a limit on the total request, and it is set explicitly in Compose.
- The weights are a read-only volume. The container runs as a normal user, with a read-only root filesystem if it works.
- No published port, and a Compose network that only the Video worker shares with it (section "Network boundary").
- CPU only (the VM has no GPU recorded). Text stays on the `tools` VM; nothing goes to a hosted service.

**How Video reaches it.** `MODEL_PROVIDER=local`, `MODEL_NAME` (the model's name as the server reports it) and `MODEL_LOCAL_URL` in `.env`; the URL is a Compose service name, never a public address. I found no environment setting for the model call's total timeout in `libs/model_interface/config.py` or its README on `main`; the interface's default is 120 s ("starting value; tune in the lab"), which a 17,000-token prompt on CPU will not meet. The transport PR adds **one** setting for the total time of a model call in the interface's own configuration (for example `MODEL_TIMEOUT_S`, documented in `.env.example`) that every module can read, and the value is taken from the gate 2 run, not guessed. Grading's draft job limits a job to 300 s on the assumption of two attempts of 120 s each; that limit has to be derived from the real value once the gate 2 run sets it.

## What was checked, and how

All on 2026-12-19, from the project pages, without downloading any model or image:
- GitHub API: the latest release of `ggml-org/llama.cpp` (tag, date), the tag object and the commit it points to, the licence field.
- `tools/server/README.md` at the tag: `/v1/chat/completions`, `response_format` (`json_object`, `json_schema`), `--host` (default `127.0.0.1`), `--api-key`, `-to` (default 3,600 s), `--parallel`, `--no-webui`, `--slots`, `--props`, `--metrics`.
- `.devops/cpu.Dockerfile` and the CMake options at the tag (why we do not use the project's Dockerfile).
- Hugging Face: the GGUF repository's file list with sizes and SHA-256 values, the model card (licence, layers, key-value heads, context length) and the `config.json` of `Qwen/Qwen2.5-7B-Instruct` (hidden size 3,584, 28 attention heads, 4 key-value heads, 28 layers, 32,768 positions).

## Resource limits (gate 1)

Caps are set in Compose and enforced by Docker, as in 0031 (`cpus`, `mem_limit`, `memswap_limit` equal, `pids_limit`, hardening). **Everything in the second column is an estimate** until the gate 2 run.

| Item | Estimate and rule |
|---|---|
| Weights in memory | 4.36 GiB (the file size; llama.cpp maps the file) |
| Key-value cache for a 32,768-token context | Per token: 2 (keys and values) x 28 layers x 4 heads x 128 values (3,584 / 28) x 2 bytes = 57,344 bytes. For 32,768 tokens: 1,879,048,192 bytes = **1.75 GiB** (16-bit cache, the default). |
| Compute buffers | not known; the first run measures them |
| Estimated peak | about 6.1 GiB plus the buffers |
| `mem_limit` and `memswap_limit` | **8 GiB** (the estimate plus room for the buffers); a higher cap needs a new note here |
| `cpus` and `-t` | **4**, the same as the speech service, on the 8-core VM (decision 0031: `nproc` 8). The two services are capped separately, so together they can ask for all 8 cores; the pipeline runs speech before chapters and summary for one lesson, but two lessons can overlap, so the measured times are taken with both busy as well. |
| Capacity check | 8 GiB (this) + 5 GiB (the speech cap for `medium.en`) + the other services (about 0.4 GiB on 18 December) is about 13.4 GiB of 31 GiB. This passes on paper and is **read again from the VM on the day**. |
| `pids_limit` | 64 |

The context size `-c` is set to **32,768** (the model's own limit). A prompt longer than that cannot be sent in one call; how the server answers (error or truncation) is measured. If a 97-minute transcript plus the instructions does not fit, the Video task splits the transcript (a design decision for FR-V-05, not made here).

**How it is checked.** A compose test (like `test_video_compose_speech.py`) fails if the service has `ports`, lacks the caps, shares a network with anything but the worker, or mounts the weights read-write. On the VM: `docker inspect --format '{{.HostConfig.NanoCpus}} {{.HostConfig.Memory}} {{.HostConfig.MemorySwap}}'` and `docker stats --no-stream` during the evidence run.

## Text handling, logs and retention (gate 2)

**Status: NOT VERIFIED.** I have read the documentation, not the server source, and a documentation line is not a fact about a running container. Every row is confirmed on the container with the made-up transcript.

| Question | What I know now | Confirmed on the container by |
|---|---|---|
| Does the server keep prompts or answers on disk? | Not known. The README names slot saving only with an explicit path, which we do not set. | Read-only root filesystem, no writable volume; after a run `docker diff` lists no new file. |
| Do logs contain the prompt or the answer? | Not known. The server prints request lines; whether it prints the text depends on its log settings. | `docker logs` after a run is searched for words that appear only in the made-up transcript; the output goes in the results (without the text itself). If the words are found, the log options are changed and the run is repeated. |
| Are prompts reachable from outside the container? | `/slots` and `/props` can show state; we start with `--no-slots` and without `--props`. The built-in web page is off (`--no-webui`). | The four reachability checks below, plus a request to `/slots` and `/props` from the worker, which must be refused or empty. |
| Largest accepted prompt and total time | The context limit is 32,768 tokens; the total time of one call is not known and the socket timeout is not a limit on it. | A call with a prompt at about 90% of the context, and one over it; the time of each, the token counts the server reports, and the peak memory. |
| What happens to an interrupted call | Not known. | The client is killed halfway once; the server is checked to be idle and its memory to fall back. |
| Does the same input give the same output? | With `temperature` 0 and a fixed `seed`, expected but not guaranteed (threads, batching). | The same call is run five times; the answers are compared and the result is recorded. |
| Does the schema hold? | The server builds a grammar from the schema. | 20 calls with the B5.1 chapters schema on the made-up transcript: how many answers are valid JSON, and how many pass the interface's own validation. The same is run for the Grading task: a few calls with `grade_draft` (prompt `grade_draft/v1`) on made-up input, because its input size and output shape differ from the chapters task; its time and its valid-JSON count are recorded **separately**, not mixed with the chapters numbers. |

## Network boundary and how it is verified (gate 3)

**Status: NOT VERIFIED.** The intended topology is the same as in 0031, in its own internal network `video-model` shared only by the service and the Video worker: no `ports:`, no `network_mode: host`, the weights mounted so no internet is needed at run time, and the worker reaches it by its Compose name. The server has **no login** (we do not set `--api-key`), so the network boundary is the only protection.

Four checks, run once after the first start, output pasted into the results:
1. From the Video worker, `GET /health` of the service answers 200.
2. From each other service (`video-web`, `video-upload-hooks`, `video-tusd`, the database, `learnops-gw`, and the speech service): the same request fails, and so does a `POST /v1/chat/completions`. A short loop over `docker compose ps --services` skips none.
3. On the host: `docker port <container>` prints nothing and `ss -ltn` shows no new listening port.
4. From inside the container: a connection to an outside address fails.

## Build check (lab, 2026-12-19)

The image was built on the `tools` VM from `modules/video/docker/model/Dockerfile` (pull request #496), with `docker compose -p learnops --profile model build video-model`. The checks that the first build was to settle:

- **The Dockerfile's commit check passed** (the build stops if `git rev-parse HEAD` is not the pinned commit), and the built `llama-server --version` reports commit `7b923e6` (the pinned `7b923e60…`), `version: 1.2.0-dev (build 1, commit 7b923e6)`, built with GNU 11.4.0.
- **The target `llama-server` built** to 100% in about 2.5 minutes, with no Node or npm in the image, and no CMake option was ignored (the log has no "Manually-specified variables were not used" block, so `LLAMA_BUILD_UI`, `LLAMA_BUILD_TESTS`, `LLAMA_BUILD_EXAMPLES` and `LLAMA_CURL` are known to this tag). The one CMake warning is from the bundled `vendor/cpp-httplib`: "OpenSSL not found, HTTPS support disabled", which is wanted (the server speaks plain HTTP on the internal network only).
- **Finding: the first build was not "without the web app".** `LLAMA_BUILD_UI=OFF` only skips building the UI from source. At this commit `llama-server` always links a UI library, and `LLAMA_USE_PREBUILT_UI` (default ON) made the build download `https://huggingface.co/buckets/ggml-org/llama-ui/resolve/latest/dist.tar.gz` (an unpinned "latest" archive; "archive verified and extracted", 301 assets embedded). That breaks "no web app" and "pinned" above. The Dockerfile now sets `-DLLAMA_USE_PREBUILT_UI=OFF` (which forbids that download, from `scripts/ui-assets.cmake` and `ui/apps/chat/CMakeLists.txt` at the pinned commit); the first image is not to be used. The web page is refused at run time too (`--no-webui`).
- **Rebuild (lab, 2026-12-19, from commit `6ed10de`):** `build_exit=0`. A search of the build log for `huggingface` finds nothing; the `UI:` lines say "no assets available - building without an embedded UI" and "UI: embedded 0 assets" (the line "prebuilt UI version: latest" only prints the option's default value; no archive was fetched). `llama-server --version` still reports `1.2.0-dev (build 1, commit 7b923e6)`. So the server builds without any UI and the build downloads nothing but the pinned source.
- The first image was 156 MB on disk (41 MB compressed). Nothing was started and no weights were downloaded; **the three gates stay NOT VERIFIED**.

## Not checked or not known yet

- **Speed.** I have not measured tokens per second on this VM. The 30-minute budget (G-7) covers the whole path from recording to captions, chapters and index. The speech server took about 0.2 times real time on a generated 60-second tone on 19 December 2026 (a tone is not speech, so this is only a hint); the share left for chapters and summary is whatever remains after the real speech run, and the measurement decides whether this model is usable at all.
- **Quality.** Whether a 7B model writes useful chapter titles and summaries is a quality question for the mentors' review (AI output is only ever a draft, A7 rule 5); this record measures validity, size and time only.
- **Ollama** (also MIT) and **vLLM**: not evaluated. Ollama has its own API and an OpenAI-compatible one; if it is wanted instead, it needs its own note, decided by the owner and the peer.
- The build of `llama-server` without the web app (see "How it runs"), and the licences of the packages inside the build image: listed before the build PR, as 0026 did.
- The hosted provider and the production model: the guide's (Q19, Q67).
- A GPU: not recorded; the plan is CPU only.

## What I will measure and report (not from the README)

**Before the gates are `VERIFIED`** (made-up transcript): everything in the "Text handling" table, the peak memory against the cap, tokens per second for the prompt and for the answer, the time of a 17,000-token call, valid-JSON rate over 20 calls, and the four network checks.
**After all three gates are `VERIFIED`** (real B8.5 transcript from the speech step): the time and peak memory of the chapters and summary calls on the 97-minute transcript, and the share of the G-7 budget they take together with speech. If it is too slow, I say so and it goes into the Release 3 waiver. Nothing is measured on fakes.

## Decisions for the owner and the peer

1. **The protocol:** OpenAI-compatible `POST /v1/chat/completions` with a JSON schema in `response_format`, for the `local` provider. Owner: yes. Peer: to confirm in review.
2. **llama.cpp `v1.2.0`** as the first engine, built from the tag with our own Dockerfile. Owner: yes. Peer: to confirm in review.
3. **Qwen2.5-7B-Instruct, `Q4_K_M`** (Apache-2.0), one download of the two files from the Hugging Face repository named above, on the `tools` VM, checked against both SHA-256 values. Owner: yes. Peer: to confirm in review. No download until this record is `Accepted`.
4. **The transport and its timeout setting:** the owner writes the transport PR and the peer reviews it; the PR adds one total-timeout setting in the interface's configuration (see "How Video reaches it"). Owner: yes. Peer: to confirm in review.

Still the guide's, by his own list: the production choice, a hosted provider and its key or money, PRD text, contract changes after the freeze, licence exceptions outside C-11, and lab infrastructure that is not a tool on the `tools` VM.

## Undo

`docker compose rm -sf video-model`, remove the weights volume, and remove the `MODEL_LOCAL_URL` and `MODEL_NAME` lines from `.env`. The `local` provider then refuses to start, as it does today. Also `docker network rm` the `video-model` network.
