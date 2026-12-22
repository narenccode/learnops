# G-6 caption WER: what the guide, the peer and the owner must decide before the baseline

**Status: PROPOSAL for the guide. Nothing here is decided, measured or approved.** It collects, in one place, the
decisions that the method already written in decision 0002 (section 7.7, "proposed text, 2026-12-17") still waits for.
It does not repeat that method. Requirements: PRD G-6, C4.7 (third box), App-C 7, B8.5, FR-V-04.

## What already exists

| Item | State |
|---|---|
| Data set: five B8.5 lectures, 2380 s, `checked` reference transcripts, consent lines (decision 0004) | COMPLETE |
| Method `official-v1`: normalisation, tokenisation, micro-average, bootstrap interval, second figure (decision 0002, 7.3 and 7.7) | **Proposed text; not accepted** |
| Scoring tool `libs/speech_eval` (word-level edit distance, per-lecture and pooled WER, refuses an `official` run without an approved normaliser) | Merged, with the test normaliser only |
| Lab speech service (decision 0031, whisper.cpp, `ggml-small.en.bin` first) | Gates VERIFIED and confirmed by the peer on 21 Dec 2026. On 22 Dec the 90-minute lesson's audio (joined B8.5 lectures) and one lecture went through it; no WER was computed |
| `official-v1` in code, the bootstrap interval, the Whisper-normaliser second figure | **Not built.** One Video pull request after acceptance (7.7 names this gap) |

## Decisions asked for

| # | Decision | Recommendation (the owner's; the guide decides) |
|---|---|---|
| 1 | Accept `official-v1` as the baseline normalisation: NFKC, lower case, apostrophes kept inside words, hyphens and slashes to spaces, other punctuation removed, fillers `um uh erm hmm` removed, no British/American merging | Accept as written |
| 2 | The spoken-form conventions for digits (cardinal words without "and", `point` plus digits, `percent`, `rupees`/`dollars`, ordinals to 31st, `h:mm`). 7.7 says these are choices of the record, not of an earlier decision. The owner and the peer confirm them; the guide accepts | Accept; any other digit form is left as written and **counted and listed separately** in the report |
| 3 | Aggregation: pooled (micro) WER as the primary figure, each lecture reported with its word count | Accept |
| 4 | The 95% bootstrap interval over five lectures (wide, and the report says so). The tool does not compute it yet | Accept, and build it in the same pull request as `official-v1` |
| 5 | The second figure with Whisper's own English normaliser, never the primary one. It needs that normaliser's code (the openai/whisper project; its licence must be re-checked before adding, CLAUDE.md rule 10) | Accept **only if the licence check passes**; otherwise drop the second figure and say so in the report |
| 6 | Which engine is baselined: the lab whisper.cpp service of decision 0031 only, first with `ggml-small.en.bin`; `ggml-medium.en.bin` only if the 30-minute budget (G-7) needs it and the owner and peer record it | Accept |
| 7 | How the G-6 target is fixed after the baseline (PRD: "fixed from the first baseline run"). Options: (a) the pooled baseline WER rounded up to the next whole percent; (b) the upper end of the bootstrap interval; (c) the guide names a number after seeing the report | (a), reviewed once after the first adoption test; the guide may choose (b) or (c) |
| 8 | The method changes after the baseline: rerun and record the change (already in 7.7, guide of 15 Nov) | Confirm |

## Conditions that stay as they are

- The B8.5 audio goes only to the lab speech service, and the
  copies are deleted when the last B8.5 measurement is recorded (decision 0011). No hosted provider. **Today the joined and short test videos are kept past the G-7 runs for the Thursday 24 Dec demo, to be deleted after it; the originals stay until this WER is recorded.**
- A WER from a fake provider or from made-up text is never reported as G-6 evidence.
- The report uses `docs/evaluation/g6-wer-report-template.md`, with no transcript text, audio or links to recordings.

## Order after the guide answers

1. Owner and peer confirm decision 2 in writing (a comment on the pull request that records the acceptance).
2. One Video pull request: `official-v1` with unit tests, the bootstrap interval and (decision 5) the second figure.
3. Lab run on the five lectures; the report goes into the App-C 7 decision record; the guide fixes the target (decision 7).
