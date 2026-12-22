# G-7 and C4.7: what the guide still decides after the 22 December lab runs

**Status: DECISIONS for the guide. Nothing here is decided.** This replaces the earlier options note on where the 90-minute test
recording comes from: that question was answered by running option B (the five B8.5 lectures joined and looped to 90 minutes,
as that note recommended). The numbers, the setting and the limits are in `docs/releases/r3.md`. Requirements: PRD G-7, C4.7 (second box),
FR-V-05, FR-V-06.

## What was measured (lab, CPU only, 22 Dec 2026, one run each)

| Run | Result |
|---|---|
| Whole transcript to the model | Failed: 63,532-token prompt, 32,768-token window |
| Default condensed input (budget 20,000) | Ready in 44 min 17 s |
| Budget 4,000 (about 3,200 tokens) | **Ready in 25 min 54 s**; speech about 21 min, chapters about 4 min |

The code (#597) is on `main`. **The default budget is still 20,000, so a fresh install does not meet G-7**; the 25 min 54 s run used
`VIDEO_CHAPTERS_INPUT_BUDGET=4000` set by hand. The recording is looped speech, so chapter and summary quality were not judged on it.

## Decisions asked for

| # | Decision | Recommendation (the owner's; the guide decides) |
|---|---|---|
| 1 | Is a joined, looped B8.5 recording accepted as the 90-minute recording for C4.7 and G-7, with that limit written in the release notes? | Accept, as the earlier note proposed |
| 2 | Is one run with a margin of about 4 minutes enough to tick the box, or must it be repeated? | Repeat once on images rebuilt from `main`, and once on a real (not looped) recording, then tick |
| 3 | Make 4,000 the default of `VIDEO_CHAPTERS_INPUT_BUDGET` (and `VIDEO_SUMMARY_INPUT_BUDGET`), so G-7 holds without a hand-set variable? The cost is coarser chapters (each block keeps its first 30 words) | Yes, in one small Video pull request after decision 2's repeat run |
| 4 | Is a CPU-only lab acceptable for G-7, or should a GPU host be provided (far more margin)? | Accept CPU for Release 3; note the margin in the notes |
| 5 | 700 MB upload through a 100 MB proxy (G-8): there is no proxy on the lab. Provide one, or decide how the box is closed | The guide provides a proxy on the lab; the owner runs the check |
| 6 | Keep the B8.5 joined and short test videos on the lab until 24 Dec for the Thursday demo, then delete them (decision 0011 says delete after the last measurement; the five originals stay until the WER is recorded) | Accept; deletion recorded in the evidence |

The lab permission changes, the question about the database password and the BigBlueButton name resolution are in issue 112.

## Conditions that stay

- B8.5 audio and transcripts go only to the lab speech and model services (decisions 0011, 0031, 0032); never to a hosted provider; never into the repository.
- A measurement states the data set, date, who measured and start and end from the job log (PRD E3); the 30 minutes run from "upload complete" to the lesson `ready`.
