# Video: versions and licences of PostgreSQL, Docker and Docker Compose (ffmpeg still to verify)

**Date:** 2026-12-06
**Status:** recorded by the Student 4 owner, as `docs/design/video.md` section 8 asks, before the first Release 3 pull request that depends on these rows. **Docker, Compose and PostgreSQL: licences verified; lab host versions NOT VERIFIED. ffmpeg: NOT recorded** (needs the tools host and the guide's choice, Q10).
**Owner:** Student 4
**Requirement:** PRD A10 (stack), C-11 (licences); design `docs/design/video.md` section 8 and Q10
**Contracts touched:** none
**Numbering:** 0025, the next free number when this was written (`main` has 0001 to 0023; pull request #303 proposes 0024). It is taken again at merge if another record has merged first.

## What was checked, and how

| Item | Version | Licence | Source read on 2026-12-06 | State |
|---|---|---|---|---|
| PostgreSQL | **16** (fixed by PRD A10). Current 16 minor release: **16.16** (postgresql.org versioning page). Student 1 ran the shared migration tests on 16.16 on their machine (pull request #303). | **PostgreSQL License**, a permissive licence "similar to the BSD or MIT licenses" (postgresql.org/about/licence; `COPYRIGHT` file of the `postgres/postgres` repository) | the two pages above | Licence verified. The version of the **lab host** is NOT VERIFIED: run `psql --version` there. |
| Docker Engine (moby) | Latest release on GitHub: `docker-v29.10.1`. The lab host's version is not known. | **Apache-2.0** (`LICENSE` of `moby/moby`, read through the GitHub API) | the `LICENSE` file and the releases list | Licence verified. Lab host version NOT VERIFIED: run `docker --version` there. |
| Docker Compose | Latest release on GitHub: `v5.8.1`. The lab host's version is not known. | **Apache-2.0** (`LICENSE` of `docker/compose`, read through the GitHub API) | the `LICENSE` file and the releases list | Licence verified. Lab host version NOT VERIFIED: run `docker compose version` there. |

PostgreSQL, Docker Engine and Docker Compose are separate programs that the tools host runs. They are not linked into our code and are not in `requirements.txt`, so C-11's dependency rule is met by their permissive licences.

## Developer machine, for information only

The Student 4 development machine runs Docker Desktop with Docker 29.9.2 and Compose v5.6.1. **Docker Desktop is a different product with its own terms.** It is a developer tool here, not a project dependency, and nothing in the repository requires it: the Compose file runs on Docker Engine with the Compose plugin. Its engine was not running when this was written, so the image build and `docker compose up` of the Video skeleton (#306) have **not** been run.

## What this does not settle

- **ffmpeg (design Q10):** not recorded. The lab image's `ffmpeg -version` output, with its configuration line, is still needed from the tools host, and the guide chooses if an LGPL build cannot write H.264/AAC. FR-V-03 does not start until that is settled (see the Release 3 plan).
- **Lab host versions:** the three `... --version` commands above, run on the tools host, close the NOT VERIFIED rows. Please append the output to this record (date, host name omitted).
- **`tusd`:** pinned in the pull request that adds it (design section 8).

## Why the design table is not edited

The Video design is Approved. Section 8 says these rows are recorded in a decision record and in the release notes, "not by the design approval", so the table keeps `TO VERIFY` and this record is the answer. The Release 3 release notes will copy the table above.
