# 0031. Video: the lab speech candidate (whisper.cpp server)

**Date:** 2026-12-18
**Status:** **Accepted** (the peer approved and merged the pull request of this decision, #464, on 2026-12-19). The service is installed and running on the lab (`tools` VM) and was run on made-up and generated test data only; the evidence is in the sections below and in pull requests #487 and #495. All three gates are recorded `VERIFIED`, and the peer confirmed them on 2026-12-21 on condition that this status line is corrected (this change). **Decided by the owner (Nagashree) and the peer reviewer (Harshitha).** The guide wrote on 18 December 2026 that he does not need to approve this record ([comment on issue #112](https://github.com/narenccode/learnops/issues/112#issuecomment-7836673523)). B8.5 audio may go to this service only as the other rules of this record say (approved team recordings, audio only, kept out of the repository).
**Scope:** the lab, and approved B8.5 test recordings only. This is an evaluation candidate, not a production-ready recording
workflow, and nothing here says otherwise.

**Gate status** (a gate is `VERIFIED` only when its runtime evidence is written in this file; source reading and the plan are not evidence):

| Gate | Status | Stays closed until |
|---|---|---|
| 1. Resources | **VERIFIED** on 2026-12-18 (peer to confirm in review) | The VM's core count, available memory and the other services' use are recorded here, and the capacity check is done (table in section "Resource limits"). The memory peak of the 97-minute run is recorded in section "Gate 2 results": **1.84 GiB sampled**, against the 3 GiB limit. |
| 2. Audio handling, retention, logs | **VERIFIED** on 2026-12-19 (peer to confirm in review) | The five rows of section "Audio handling" are confirmed on the running container and in a real run of the captions step (section "Gate 2 results"). Row 5 (retention of the extracted WAV) was confirmed with the real captions step on the VM, first with the branch code and then **repeated on the worker image built from `main` after PRs 490 and 491 were merged** (2026-12-19): after a successful run and after a failed one the scratch folder was empty and the lesson folder held only the files the step writes. The first run used the code of PR 490 (`c1a8d45`) and PR 491 (`b295441`) mounted into the image; the repeat used the integrated image, with nothing mounted over it. The **tested** upload size is recorded (the source sets no payload limit, so no largest size is claimed); the server's own read and write timeouts (600 s each, fixed in the source, no command-line flag) are recorded next to the measured run time of the generated test file of the same size (not a B8.5 recording). |
| 3. Network boundary | **VERIFIED** on 2026-12-19 (peer to confirm in review) | The four reachability checks have been run against the deployed Compose stack and their outputs are recorded. |

**While any gate is not `VERIFIED`: no B8.5 recording is sent to the service.** On 2026-12-19 the evidence for gates 2 and 3 was written below; gates 2 and 3 are now `VERIFIED` too (a peer confirms in review), which makes all three; the other rules for real recordings (approved team recordings only, decision 0002 question 4) still apply. Installing and running the service on test data, to produce the evidence for the gates, is allowed (guide, [issue #112](https://github.com/narenccode/learnops/issues/112#issuecomment-7836673523)); the weights download and the container build follow the rules of this record.

**Which audio the evidence runs use.** Every evidence run for gates 2 and 3 (the tested upload size, the 600 s timeouts, an interrupted request, `docker diff`, the logs, the peak memory) uses a **generated test file of the same size, not a B8.5 recording**: a 16 kHz mono WAV of about 5,832 s (about 187 MB) made with the project's own ffmpeg from a generated signal (for example `ffmpeg -f lavfi -i "sine=frequency=440:duration=5832" -ar 16000 -ac 1 test.wav`). Nothing is downloaded for it (decision 0002 question 8). B8.5 audio is sent **only after all three gates are `VERIFIED`**. The B8.5 runs (the 97-minute timing and the WER baseline) come after that. A generated signal holds no speech, so its run time says nothing about the 30-minute budget (G-7); that figure is taken on the B8.5 file.
**Number:** 0031 (0030 is the last number on `main`).
**Requirements:** PRD B5.4, C-10, C-11, C-12, FR-V-04, G-6, G-7; decision 0002 section 8 point 4 and question 7
**Contracts touched:** none.

## Context

The lab has no speech endpoint (decision 0002 section 3). On 18 December 2026 the guide answered on issue #112 that I may set up a
Whisper-family candidate on the `tools` VM, on three conditions: a decision record first (engine, version, licence, where the
weights come from); a container reachable only from the Video containers, with a CPU and memory limit; and that I report what I
**measure**, not what the README says. This record is that first condition. It follows the rule of decision 0002 section 8 point 4:
the engine is a candidate, not a choice. The guide's later comment on #112 (18 December 2026) removed the exclusion of speech and
language-model lab candidates and left the decision to the owner and the peer. For lab candidates only, this record replaces the
clause "with the guide's approval for the engine" of decision 0002 section 8 point 4 and question 7. The engine there stays a
candidate, and the **production** engine choice stays the guide's.

## Proposal

Run **`whisper-server`** from the [whisper.cpp](https://github.com/ggml-org/whisper.cpp) project, built from the source at the tag
below, unmodified, in a Docker container on the `tools` VM.

| | |
|---|---|
| Engine | whisper.cpp, `examples/server` (`whisper-server`) |
| Version | tag `v1.9.6` (published 2026-11-23), **commit `96ec4d9823e9d0211944172da35f9f29134af990`**. `refs/tags/v1.9.6` is an annotated tag; its own object id is `00c1630c14fc8fc187aa4c5ae3975d81ac2e6517` and it points to that commit (read with the GitHub API on 2026-12-18). After the checkout, `git rev-parse HEAD` must print the commit, not the tag object. |
| Licence of the engine | MIT ("Copyright (c) 2023-2026 The ggml authors"), read from `LICENSE` at the tag on 2026-12-18 |
| Weights, first run | `ggml-small.en.bin` (English only, 466 MiB, 487,614,201 bytes by the Hugging Face file list on 2026-12-18) |
| Weights checksums to match after download | SHA-256 `c6138d6d58ecc8322097e0f987c32f1be8bb0a18532a3f88f734d1bbf9c41e5d` (listed by Hugging Face for this file, size 487,614,201; read from the file's pointer page on 2026-12-18) **and** SHA-1 `db8a495a91d927739e50b3fc1cc4c6b8f6c2d022` (from the project's own `models/README.md` at the tag, a second source). Both must match. |
| Weights, only if the 30-minute budget (G-7) holds | `ggml-medium.en.bin` (1.5 GiB). No other model without a new decision by the owner and the peer, recorded here. |
| Where the weights come from | <https://huggingface.co/ggerganov/whisper.cpp>, the repository that the project's own `models/README.md` names. One download, on the `tools` VM, by the team. |
| Licence of the weights | MIT. OpenAI's README says "Whisper's code and model weights are released under the MIT License" (`openai/whisper`, read 2026-12-18); the Hugging Face metadata of `ggerganov/whisper.cpp` also says MIT. I read the model card again at the moment of download and record it here. |
| Language | `en` (B5.4 call is `transcribe(audio_path, language="en")`) |

**Why this engine first.** It is MIT, it has a stable tagged release, it has an HTTP server in the project itself, and the server
returns word times in `verbose_json` (`segment["words"]` in `examples/server/server.cpp`). The other candidate in decision 0002,
faster-whisper through `speaches`, has only release candidates (v0.9.0-rc.3, 2025-12-27); it stays a fallback and needs its own record
and a decision by the owner and the peer before anything is installed.

**How it runs.**
- Image built from the tag with **our own small Dockerfile** in `modules/video` (a later PR), not the project's `main.Dockerfile`:
  that one downloads a model during the build and installs Ubuntu's `ffmpeg` package, which is a GPL build (decision 0026). Ours
  builds only the server, installs no `ffmpeg`, and does not use the server's `--convert` option. Video's own LGPL ffmpeg (0026)
  makes the 16 kHz mono WAV first.
- The weights are a read-only volume. The container runs as a normal user (not root), with a read-only root filesystem if it works.
- No published port, and a Compose network that only the Video worker shares with it (section "Network boundary" below). This matters
  because the server has a `/load` request that loads a model file from a path, no login, and sends `Access-Control-Allow-Origin: *`
  by default (`server.cpp`); its README warns to run it in a sandbox and not with administrator rights.
- **Binding.** The server listens on `127.0.0.1` by default (`--host`, server README). Inside a container the Video worker can reach it
  only if it is started with `--host 0.0.0.0`, on the internal `video-speech` network. Because the server has no login, that network
  boundary (gate 3) is the only protection; without `--host 0.0.0.0` reachability check 1 below would fail.
- CPU and memory are capped in Compose (section "Resource limits" below).
- Audio stays on the `tools` VM (decision 0011); nothing goes to a hosted service.

**How Video reaches it.** `SPEECH_PROVIDER=local` and `SPEECH_LOCAL_URL` in `.env` (a Compose service name, never a public address).
The transport that calls `POST /inference` and turns the answer into the B5.4 transcript is a separate PR in `libs/model_interface`,
which Grading owns, so Harshitha reviews it. Until it exists the speech interface refuses `local`, as it does today.

## What was checked, and how

All on 2026-12-18, from the project pages, without downloading any model or image:
- `LICENSE` of whisper.cpp at the tag `v1.9.6`: MIT.
- The tag's commit, and `.devops/main.Dockerfile` at the tag (base `ubuntu:22.04`; downloads `base.en` during the build; installs
  Ubuntu's `ffmpeg`; entry point `bash -c`). This is why we do not use it as it is.
- `examples/server/README.md` and `server.cpp` at the tag `v1.9.6`: `/inference`, `/load`, `verbose_json`, the word list,
  `--convert` needs ffmpeg and a temporary file, what is logged, no payload limit set, `read_timeout = 600` and `write_timeout = 600`
  seconds in the server's parameters (lines 66 and 67), applied with `set_read_timeout` and `set_write_timeout` (lines 1264 and 1265;
  no command-line flag for either), the warning about uploads and privileges.
- `models/README.md` at the tag: the model table with SHA-1 values (`small.en`: `db8a495a91d927739e50b3fc1cc4c6b8f6c2d022`).
- Hugging Face file list for `ggerganov/whisper.cpp`: file names and sizes, and the SHA-256 of `ggml-small.en.bin` (from its pointer page).

## Resource limits (gate 1)

The caps are set in the Compose file and are enforced by Docker (`cpus` uses the CFS quota; `mem_limit` is a cgroup memory limit with
`memswap_limit` equal to it, so the container cannot use swap to get around it). In `compose.yaml`:

| Setting | Value | Why |
|---|---|---|
| `cpus` | **N = the VM's core count divided by 2, rounded down, at least 2.** The number is written here from `nproc` before install. | The transcode of the joined lecture used about 477% CPU, so there are at least 5 cores. `cpus` is a **cap**: the speech container may use at most N CPU-equivalents. It does not pin it to particular cores or reserve the rest for other services; under load the scheduler still shares the host. |
| `-t` (server threads) | the same N | More threads than the cap only wastes time. |
| `mem_limit` and `memswap_limit` | **3 GiB for `small.en`; 5 GiB for `medium.en`** | Estimate: model about 852 MB (`small`) or about 2.1 GB (`medium`) (whisper.cpp README memory table); plus the request body, 187 MB for the 97-minute WAV, held twice while the multipart upload is parsed (about 374 MB); plus the decoded audio as 32-bit floats, 5,832.58 s x 16,000 x 4 bytes = about 373 MB. That is about 1.6 GB (`small`: 0.85 + 0.37 + 0.37) and about 2.85 GB (`medium`: 2.1 + 0.37 + 0.37), before working buffers. The 3 GiB and 5 GiB caps leave room for those buffers; the first run measures them. |
| `pids_limit` | 64 | A server with a few threads needs no more. |
| Container hardening | `user` not root, `read_only: true`, `cap_drop: [ALL]`, `security_opt: [no-new-privileges:true]`, weights volume `:ro` | Same reason as the network rule. |

**Resource assessment, read on the `tools` VM on 2026-12-18 (`nproc`, `free -h`, `df -h /`, `docker stats --no-stream`). Status: recorded; capacity check done.**

| Item | Value |
|---|---|
| VM core count (`nproc`) | **8** |
| CPU cap N (rule above) and `-t` | **N = 4** (8 / 2), so `cpus: 4` and `-t 4` |
| VM total memory and memory available now (`free -h`) | **31 GiB** total (Docker shows 31.34 GiB), about 30 GiB available, 752 MiB used, no swap. Disk `/`: 291 GB, 277 GB free |
| Memory the other services use now (`docker stats --no-stream`, all running containers) | Seven containers (`video-web`, `video-tusd`, `video-upload-hooks`, `video-worker`, `learnops-gw`, `gitea`, `learnops-db`) use about **0.4 GiB** together (largest: `gitea` 156 MiB, `video-web` 61 MiB); each uses under 1% CPU. The Video worker was idle at that moment, so a transcode raises CPU use (the joined lecture used about 477%). |
| Capacity check: `mem_limit` + the other services' use stays under the total with a margin, and the cap leaves room for them | **Passes.** 5 GiB (`medium.en` cap) + 0.4 GiB is about 5.4 GiB of 31 GiB, so at least 25 GiB stay free; the speech service is capped at 4 CPU-equivalents of the 8, so up to 4 remain for other workloads, subject to scheduler contention. Even a busy Video worker leaves room. |
| Memory **estimated** by this record: about 1.6 GB (`small.en`), about 2.85 GB (`medium.en`) | estimate only, from the README table and the audio size |
| Memory **measured** at peak on the evidence run with the generated 5,832 s test WAV (`docker stats`), and later on the 97-minute B8.5 file | NOT MEASURED |

**Raw output** (read on the `tools` VM on 2026-12-18, copied from the terminal; so the peer can confirm from the output, not from my summary):

```
$ nproc
8
$ free -h
               total        used        free      shared  buff/cache   available
Mem:            31Gi       752Mi        17Gi        19Mi        13Gi        30Gi
Swap:             0B          0B          0B
$ df -h /
Filesystem      Size  Used Avail Use% Mounted on
/dev/vda1       291G   15G  277G   5% /
$ docker stats --no-stream
NAME                          CPU %    MEM USAGE / LIMIT      MEM %   PIDS
learnops-video-web-1          0.22%    61.13MiB / 31.34GiB    0.19%   2
learnops-video-tusd-1         0.00%    7.551MiB / 31.34GiB    0.02%   10
learnops-gw                   0.27%    46.02MiB / 31.34GiB    0.14%   3
gitea                         0.31%    156.4MiB / 31.34GiB    0.49%   18
learnops-video-upload-hooks-1 0.28%    57.51MiB / 31.34GiB    0.18%   2
learnops-video-worker-1       0.02%    38.76MiB / 31.34GiB    0.12%   2
learnops-db-1                 0.00%    36.18MiB / 31.34GiB    0.11%   6
```

The columns of `docker stats` are shown without the network and block I/O columns; the values are as printed.

If the capacity check fails, I use `small.en` only and say so. The estimate and the measured peak are kept apart: a measured figure
replaces the estimate only in the last row, and if the first run is killed by the cap I report it; a higher cap needs a new note here.

**How it is checked.** (a) A test in `modules/video/tests/test_video_compose.py` reads `compose.yaml` and fails if the speech service
has `ports`, is missing `cpus`, `mem_limit`, `memswap_limit`, `read_only` or `user`, or mounts the weights read-write. (b) On the
VM, after start: `docker inspect --format '{{.HostConfig.NanoCpus}} {{.HostConfig.Memory}} {{.HostConfig.MemorySwap}}' <container>`
shows the numbers above, and `docker stats --no-stream` during the evidence run (the generated test WAV) shows the peak against the cap. Both outputs go into
the results.

**Caps and hardening read from the running container, 2026-12-19** (`docker inspect`, in the `learnops` project): user `10001:10001`; read-only root filesystem `true`; `cap_drop` `[ALL]`; `security_opt` `no-new-privileges:true`; `pids_limit` 64; `privileged` `false`; `nano_cpus` 4,000,000,000 (4 cores); `mem` 3,221,225,472 and `memswap` 3,221,225,472 (3 GiB, swap equal to memory). This is the live container, not the compose file.

## Audio handling, retention and logs (gate 2)

**Status: VERIFIED on 2026-12-19** (results in "Gate 2 results" below; peer to confirm in review). Everything in the middle column was read in `examples/server/server.cpp` at the tag `v1.9.6` on 2026-12-18:
it is a fact about the source, **not** about a running container. The last column says how each row is confirmed before any B8.5
audio is sent. The source sets no payload limit, so the largest accepted upload is **not known**; only the upload size that was **tested** is recorded, as
measured on the container, never inferred. It does set a read and a write timeout of **600 seconds each** (no flag to change
them). These are **socket** timeouts (how long one read or one write may wait without data), **not** a limit on the total request or on how long inference may run, and the audio length (97 minutes) is not the HTTP request time. The server's settings therefore do not tell how long inference may take; the total time of a request is measured, and the Video client's own total request timeout is recorded separately.

| Question | What the source at the tag shows | Confirmed on the container by |
|---|---|---|
| Is the uploaded audio kept? | Without `--convert` (we do not use it), the audio is read straight from the request body in memory (`read_audio_data(audio_file.content...)`); no file is written. With `--convert` it writes a temporary `.wav` into `--tmp-dir` and removes it after reading; we do not enable it. | The container has a read-only root filesystem and no writable volume; after one run, `docker diff <container>` lists no new file. |
| Do logs contain audio or transcript text? | The server prints to stderr the file name, the number of samples, the duration, threads and language (`processing '%s' (%d samples, %.1f sec) ...`), and progress only if `-pp` is given. `print_realtime` is off. No request body is logged. The file name is chosen by the caller, so Video sends a neutral name (`audio.wav`), never a lecture title. | `docker logs` after one run is read and pasted (without the text of the answer) into the results. A generated sine signal has no speech, so it cannot show whether transcript text reaches the logs: for **this check only** a short clip (under 30 seconds) of a made-up sentence, read aloud by the owner (test data, own voice, not B8.5 audio), is sent as well and the logs are searched for its words; the nginx logs are not involved because nothing goes through nginx. |
| Tested upload size and request time | `server.cpp` sets **no payload limit** (no `set_payload_max_length`), so the largest accepted upload is not known from the source. It **does** set `read_timeout = 600` and `write_timeout = 600` seconds (lines 66, 67, 1264, 1265), with no command-line flag. | The first run sends the generated 187 MB test WAV (not B8.5 audio); the result (accepted or refused, and after how long) is recorded, together with the 600 s timeouts. The 600 s values are socket timeouts, not a total limit. Video's client sets its own total request timeout (a separate setting) and I record that value next to them. |
| Cleanup after a failed or interrupted request | With no temporary file there is nothing to clean up; the memory is released when the request ends. | A deliberately interrupted request (client killed halfway) is run once; `docker diff` and memory use afterwards are recorded. |
| Retention of audio on the VM | The B8.5 lectures stay on `tools` (decision 0011). The pipeline does not extract audio yet (the transcribe step runs on a fake), so no 16 kHz WAV exists. The PR that adds the real transport also adds the audio extraction; it must write the WAV to a temporary folder under the lesson's working folder and delete it when the step ends, also on failure, and a test checks that. FR-V-15 covers raw uploads only, not this file. | The media folder is listed after the run, and the data map entry is written from that listing. |

Until all three gates are `VERIFIED`, no B8.5 recording is used at all: the evidence runs use the generated test file. After that,
only the approved B8.5 **team** recordings are used (decision 0002 question 4), and no learner or faculty
audio.

### Gate 2 results (lab, 2026-12-19)

Service: `ggml-small.en`, 4 CPUs, 3 GiB with swap equal to memory, weights mounted read-only, no published port. The test file is generated: a 440 Hz tone, 16 kHz mono `pcm_s16le`, 5,832.0 s, 186,624,078 bytes, made with the ffmpeg inside the worker image on a container without network (the host has no ffmpeg and none was installed). Sent through the real transport (`WhisperServerTransport`) from a throwaway worker-image container on the service's network.

| Check | Result |
|---|---|
| Tested upload size and request time | The whole 186,624,078-byte file was accepted in one request and answered after **695.0 s** (11 min 36 s with the container start), with 0 segments (a tone has no speech). This shows that this size is accepted; **it is not the largest size**, which was not looked for. No timeout and no error, although the time is longer than the server's 600 s socket timeouts, which fits their being socket timeouts and not a limit on the total request. The transport's own timeout (1,800 s by default) was not reached. |
| Memory | A first run: `memory.events` of the container after it showed `max 0`, `oom 0`, `oom_kill 0`. A second, identical run sampled the container's `memory.current` (bytes, page cache included, which the limit also counts) every 5 s: **134 samples, highest 1,972,084,736 bytes (1.84 GiB), 61% of the 3,221,225,472-byte limit**, run time 689.7 s, no error. This is a **sampled** peak, not the kernel's own high-water mark (the VM's kernel has no `memory.peak`); the true peak can be a little higher. After the first run the container held 1.165 GiB. |
| Audio kept on disk | `docker diff` after the run lists only `A /models` (the empty mount point of the weights volume). No audio, no temporary file. |
| Interrupted request | The caller was killed 20 s after a 97-minute request started. The server logged `client disconnected, aborted processing`; 15 s later its CPU was 0.00%, memory 1.165 GiB, and the container `healthy` and not restarted. |
| Logs | The request is logged as the fixed name `audio.wav`, the number of samples and the duration, with no text. After a 17.6 s clip of the owner's own voice reading a made-up sentence (not stored in the repository), a case-insensitive search of the container log for the sentence's words found **0** matches. |
| Answer shape on real speech | The same 17.6 s clip, 6.8 s to answer: 2 segments, each with `start`, `end`, `text` and `words`; every word has exactly `start`, `end` and `word`, in seconds, and the times are in order. Two things for the consumers: the full stop comes back as its own word with zero length, and the times carry float noise (for example 2.5300000000000002). One word was misheard, which is the model's accuracy and not a measurement of it. |
| Retention on the VM | The real captions step (`python -m video.captions`) was run in the lab worker image on a generated lesson video (8 s, a 440 Hz tone, made with the image's ffmpeg; no speech, not a B8.5 recording), against this speech service, with the step's scratch folder (`TMPDIR`) mapped to a folder on the VM so it could be listed. **Success:** exit 0, `transcript.en.json` and `captions.en.vtt` written, scratch folder empty afterwards, lesson folder holding only the video and those two files. **Failure** (speech URL pointing at a port nothing listens on): exit 2 with the plain message "lab speech service could not be reached", scratch folder empty, no output files. An earlier attempt that failed while logging the call also left the scratch folder empty. The call log (`shared.model_calls`) got one `ok` row (provider `local`, model `ggml-small.en`, 6,469 ms for 8 s of audio) and one `provider_error` row, metadata only. The run used the code of PR 490 (`c1a8d45`) and the fix of PR 491 (`b295441`) mounted into the worker image, and then **repeated on the image built from `main` after both were merged, with nothing mounted over it** (new lessons, same tone video): success exit 0, two files written, scratch folder empty; failure exit 2, no output files, scratch folder empty; the call log got one more `ok` row (6,467 ms for 8 s of audio) and one more `provider_error` row, task `speech_transcribe`. **Limits:** a process killed with SIGKILL cannot clean up, so its scratch folder stays until removed; the folder is temporary and holds the audio of one lesson. |

**Not covered by this evidence:** the accuracy of the transcripts (the WER step measures it), several requests at once, the real 97-minute recording, and a memory peak from the kernel's own counter (the peak above is sampled; the B8.5 run repeats the sampling).

## Network boundary and how it is verified (gate 3)

**Status: VERIFIED on 2026-12-19** (results in "Gate 3 results" below; peer to confirm in review). The plan below is the intended Compose topology. The compose test checks the file only (no `ports`, one
network, the caps), which is useful but does not show that other services cannot reach the service at run time; only the four
reachability checks, run against the deployed stack, do. The gate stays closed until their output is recorded here.

- A dedicated Compose network `video-speech` with `internal: true` (no route out of the VM). The speech service is attached to **only**
  this network. The Video worker is attached to its normal network and to `video-speech`. No other service is attached.
- No `ports:` and no `network_mode: host` on the speech service. The weights are mounted, so it needs no internet at run time.
- `SPEECH_LOCAL_URL` names the service by its Compose name on `video-speech`. The server's `/load` and `/inference` are reachable
  only from containers on that network, which means only the worker.

**Verification, run once after the first start and its output pasted into the results:**
1. From the Video worker: `curl -s -o /dev/null -w '%{http_code}' http://video-speech:8080/` answers 200.
2. From each other service (`video-web`, `video-upload-hooks`, `video-tusd`, the database, and `learnops-gw`): the same request fails
   (the name does not resolve or the connection is refused), and so does `POST /load`. A short script loops over
   `docker compose ps --services` so no service is skipped.
3. On the host: `docker port <container>` prints nothing, and `ss -ltn` shows no new listening port.
4. From inside the speech container: `curl -m 5 https://example.com` fails (no way out).
The compose test in gate 1 also checks that the speech service has no `ports` and exactly one network.

### Gate 3 results (lab, 2026-12-19)

The speech service was first started in its own Compose project, then in the `learnops` project from the same Compose files as the other services (`--profile speech`, `--no-deps`), and the Video worker was rebuilt and recreated from `main` so that it is on `video-speech`.

1. **From the Video worker:** `GET http://video-speech:8080/health` answers **200** `{"status":"ok"}` (run with Python, as the image has no `curl`; `/health` and not `/`). The worker is on `learnops_default` and `learnops_video-speech`.
2. **Other services:** the networks of every running container were listed. Only the speech service and the worker are on `learnops_video-speech`; web, tusd, upload-hooks, the database, the gateway and the Gitea container are not. Those six are on `learnops_default`, and the gateway and Gitea are also on the Docker `bridge` network, and a container can only reach what its networks reach. A request was then made from a throwaway container (the worker image, no speech network) on each of those two networks, `learnops_default` and `bridge`: `GET /health` and `POST /load` (empty body) to `http://video-speech:8080` both **failed with `URLError`** on both (the name does not resolve). Before the worker was attached, the same lookup from it failed with "Temporary failure in name resolution". Then, from inside each other service's own container (`video-web`, `video-tusd`, `video-upload-hooks`, the database, the gateway and Gitea), `getent hosts video-speech` found nothing in all six, and in the Video worker it resolved. That lookup is not an HTTP request, so the request itself was then made **from inside each of the six containers** (second run, same day; `GET /health` and `POST /load` with an empty body, once by the name and once by the speech container's own IP address on `learnops_video-speech`, 5 s timeout; the status page `/health` is used, as in check 1). **Result:** every request from the six failed. `video-web`, `video-upload-hooks` and `learnops-gw`: Python `URLError`, name not resolved by the name and **timed out** by the IP address; Gitea: `curl` exit 6 (could not resolve) by the name, exit 28 (timed out) by the IP address; `video-tusd`: `wget` exit 1 for all four requests (BusyBox `wget` gives no reason, so this shows a failure, not which one); the database image has no HTTP client, so a plain TCP connection to port 8080 was tried instead, and it failed for the name and for the IP address (this is a connection check, not an HTTP request). **Control:** from the Video worker, `GET /health` by the name answered **200**. The worker also reached the server by the IP address (`GET /health` answered `404 Not Found` there, which I cannot explain from these runs and did not follow up; `POST /load` answered `400 Bad Request` by name and by IP address because the body is empty). The throwaway-container requests above stay as additional evidence for the two shared networks.
3. **On the host:** `docker ps` shows `8080/tcp` with no host mapping; `ss -ltn` has no listener on 8080 (the listeners are 22, 80 and 443 on all addresses, and 53, 3000, 8000, 8010 and 8020 on the loopback address). I had no list from before the start, so I cannot show who owns each of those, only that none is the speech port.
4. **From inside the speech container:** `exec 3<>/dev/tcp/1.1.1.1/53` fails with "Network is unreachable" (exit 1), so there is no way out.

## Not checked or not known yet

- The VM's GPU: not recorded (the plan is CPU only). Cores, memory and disk are recorded above.
- Licences of everything inside the build image (Ubuntu 22.04 packages, the compiler). They are build tools and are not shipped in a
  release; I list them from the image before I ask for the licence reading, as 0026 did.
- The server's behaviour on the running container (audio kept, logs, upload limit, failed requests): the source says the above;
  the container confirms it (gate 2). The 97-minute WAV is about 187 MB (5,832.58 s at 32,000 bytes a second).
- The weights' own hash: **checked on 2026-12-19** on the `tools` VM, on the file the service runs from: size 487,614,201 bytes, SHA-256 `c6138d6d58ecc8322097e0f987c32f1be8bb0a18532a3f88f734d1bbf9c41e5d` and SHA-1 `db8a495a91d927739e50b3fc1cc4c6b8f6c2d022`. All three equal the values in the table above (Hugging Face file list and the project's `models/README.md`).
- Voice-activity detection (`--vad`) needs another model file; it is **not used** in the first run. If I test it, I read that file's
  licence first and ask again.
- Behaviour on a 90-minute recording: nothing is claimed until measured.

## What I will measure and report (not from the README)

**Before the gates are `VERIFIED`** (generated test WAV of the same size, no B8.5 audio): the file-size limit, the 600 s timeouts,
the behaviour of an interrupted request, the logs, `docker diff`, the network checks, and the peak memory against the cap.

**After all three gates are `VERIFIED`** (B8.5 team recordings): model, engine and version; protocol; word timestamps (yes or no,
with a sample); accepted audio formats; time and peak memory for the 97-minute joined B8.5 file, with the settings used; repeated or
dropped text and drift of word times; then the WER baseline on the B8.5 lectures by decision 0002 section 7.7 (needs the
`official-v1` normaliser PR first). If a run is too slow to finish, I say so and it goes into the Release 3 waiver. Nothing is
measured on fakes.

## Decisions for the owner and the peer

These were questions for the guide. The guide's comment on #112 says he does not need to approve, so the owner proposes and the peer
confirms by approving this pull request. Each decision stays limited by the three gates.

1. **Whisper.cpp `v1.9.6` as the first candidate**, with `small.en` and, only if the time budget holds, `medium.en`. Owner: yes.
   Peer: to confirm in review.
2. **Download of those weights** from the Hugging Face repository named above, once, on the `tools` VM, checked against both
   hashes. Owner: yes. Peer: to confirm in review.
3. **Build of the server from the tag** in a container with our own Dockerfile (the build runs in a container; no package is
   installed on the host). Owner: yes. Peer: to confirm in review.

Still the guide's, by his own list: the adoption test and tags, PRD text, contract changes after the freeze, hosted keys or money,
licence exceptions outside C-11, and lab infrastructure that is not a tool on the `tools` VM.

## Undo

`docker compose rm -sf video-speech`, remove the weights volume, and remove the `SPEECH_*` lines from `.env`. The Video pipeline then
behaves as today (the speech step refuses `local` until a service exists). Also `docker network rm` the `video-speech` network and
delete any WAV files the run left in the media folder.
