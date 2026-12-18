# Video: versions and licences of PostgreSQL, Docker and Docker Compose (and the tools machine)

**Date:** 2026-12-06; tools machine versions added 2026-12-17
**Status:** recorded by the Student 4 owner, as `docs/design/video.md` section 8 asks. **Licences verified on 2026-12-06. Tools machine versions read on 2026-12-17** (the table below); ffmpeg is decided in decision 0026.
**Owner:** Student 4
**Requirement:** PRD A10 (stack), C-11 (licences); design `docs/design/video.md` section 8 and Q10
**Contracts touched:** none
**Numbering:** 0025, the next free number when this was written (`main` has 0001 to 0023; pull request #303 proposes 0024). It is taken again at merge if another record has merged first.

## What was checked, and how

| Item | Version | Licence | Source read on 2026-12-06 | State |
|---|---|---|---|---|
| PostgreSQL | **16** (fixed by PRD A10). Current 16 minor release: **16.16** (postgresql.org versioning page). Student 1 ran the shared migration tests on 16.16 on their machine (pull request #303). | **PostgreSQL License**, a permissive licence "similar to the BSD or MIT licenses" (postgresql.org/about/licence; `COPYRIGHT` file of the `postgres/postgres` repository) | [versioning page](https://www.postgresql.org/support/versioning/), [licence page](https://www.postgresql.org/about/licence/), [`COPYRIGHT` at tag `REL_16_16`](https://github.com/postgres/postgres/blob/REL_16_16/COPYRIGHT) | Licence verified. **Tools machine, 2026-12-17:** `postgres:16` container, **PostgreSQL 16.16 (Debian 16.16-1.pgdg13+1)**, the current 16 minor release. |
| Docker Engine (moby) | Latest release on GitHub: `docker-v29.10.1`. The lab host's version is not known. | **Apache-2.0** (`LICENSE` of `moby/moby`, read through the GitHub API) | [`LICENSE` at tag `docker-v29.10.1`](https://github.com/moby/moby/blob/docker-v29.10.1/LICENSE), [release `docker-v29.10.1`](https://github.com/moby/moby/releases/tag/docker-v29.10.1); lab version: [tag `docker-v29.9.3`](https://github.com/moby/moby/releases/tag/docker-v29.9.3) | Licence verified. **Tools machine, 2026-12-17:** **Docker 29.9.3, build 5457199** (older than the latest release listed here). |
| Docker Compose | Latest release on GitHub: `v5.8.1`. The lab host's version is not known. | **Apache-2.0** (`LICENSE` of `docker/compose`, read through the GitHub API) | [`LICENSE` at tag `v5.8.1`](https://github.com/docker/compose/blob/v5.8.1/LICENSE), [release `v5.8.1`](https://github.com/docker/compose/releases/tag/v5.8.1); lab version: [tag `v5.7.0`](https://github.com/docker/compose/releases/tag/v5.7.0) | Licence verified. **Tools machine, 2026-12-17:** **Docker Compose v5.7.0** (older than the latest release listed here). |
| Operating system of the tools machine | Ubuntu 22.04.5 LTS, kernel 5.15.0-208, 8 CPUs, 31 GB memory (read on 2026-12-17) | not a dependency of our code | `/etc/os-release`-style banner and `nproc`, `free -h` | Recorded for information. |
| ffmpeg (the Video image) | `n8.1.3-1018-g945159fc5b-20261130`, the pinned download in `modules/video/Dockerfile`. Configuration: `--enable-version3` (LGPL v3), `--disable-libx264`, `--disable-libx265`, **no `--enable-gpl` and no `--enable-nonfree`** (the check printed `gpl flags: 0`); H.264 comes from `libopenh264`. | LGPL, as decided in decision 0026 | `ffmpeg -version` and `ffmpeg -buildconf` run in the lab image on 2026-12-17 | Settled by decision 0026; the build line above is the lab evidence. |
| tusd | `v2.10.1`, pinned in `compose.yaml` (image `tusproject/tusd:v2.10.1`) | **MIT** (`LICENSE.txt` at the tag: "Copyright (c) 2013-2017 Transloadit Ltd and Contributors", and the permission text is the MIT licence; read on 2026-12-17) | `compose.yaml`; [`LICENSE.txt` at tag `v2.10.1`](https://github.com/tus/tusd/blob/v2.10.1/LICENSE.txt), [tag `v2.10.1`](https://github.com/tus/tusd/releases/tag/v2.10.1) | Recorded. tusd runs as a separate container and is not linked into our code or listed in `requirements.txt`. The licences of the libraries inside the image were not read. |

PostgreSQL, Docker Engine and Docker Compose are separate programs that the tools host runs. They are not linked into our code and are not in `requirements.txt`, so C-11's dependency rule is met by their permissive licences.

## Developer machine, for information only

The Student 4 development machine runs Docker Desktop with Docker 29.9.2 and Compose v5.6.1. **Docker Desktop is a different product with its own terms.** It is a developer tool here, not a project dependency, and nothing in the repository requires it: the Compose file runs on Docker Engine with the Compose plugin. Its engine was not running when this was written, so the image build and `docker compose up` of the Video skeleton (#306) have **not** been run.

## What this does not settle

- **ffmpeg (design Q10):** settled by decision 0026. The build line and the `gpl flags: 0` result from the tools machine are in the table. The licence texts of the libraries inside that build are not re-read here.
- **Versions on the tools machine:** read on 2026-12-17 and written in the table; they are not pinned, so the next visit may show newer ones. The Docker Engine and Compose versions are older than the latest releases.
- **`tusd`:** `v2.10.1` is pinned in `compose.yaml`. Its licence file at that tag is MIT (read on 2026-12-17). The libraries inside the image were not checked.
- **The TLS finding (2026-12-17):** a container based on `python:3.12-slim` (OpenSSL 3.5) could not finish a TLS handshake with `pypi.org` from the tools machine's network, while `python:3.12-slim-bookworm` (OpenSSL 3.0) could. The cause is not known; see the pull request that pins the Bookworm base.

## Why the design table is not edited

The Video design is Approved. Section 8 says these rows are recorded in a decision record and in the release notes, "not by the design approval", so the table keeps `TO VERIFY` and this record is the answer. The Release 3 release notes will copy the table above.
