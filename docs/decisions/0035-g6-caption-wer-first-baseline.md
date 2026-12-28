# G-6 caption word error rate: the first baseline run

**Status:** measured on 28 December 2026. **The target is not set**: PRD App-C 7 fixes it from this first run, and the
guide decides it. Acceptance (PRD C4.7) stays PENDING until then.
**Number:** 0035, the next free number when this was written. It is taken again at merge if another record has merged first.
**Requirements:** PRD G-6, C4.7, App-C 7, B8.5, FR-V-04.
**Contracts touched:** none.

## Result

**Pooled word error rate: 16.66 %** (787 errors in 4,724 reference words). 95 % bootstrap interval over the five
lectures: **8.30 % to 28.06 %** (10,000 resamples, seed 20261224). With so few lectures the interval is rough.

| Lecture | Ref words | Hyp words | Substitutions | Deletions | Insertions | WER |
|---|---|---|---|---|---|---|
| lecture-01 | 862 | 1155 | 27 | 0 | 293 | 37.12 % |
| lecture-02 | 895 | 937 | 38 | 8 | 50 | 10.73 % |
| lecture-03 | 776 | 909 | 47 | 10 | 143 | 25.77 % |
| lecture-04 | 1178 | 1223 | 59 | 5 | 50 | 9.68 % |
| lecture-05 | 1013 | 1025 | 37 | 4 | 16 | 5.63 % |
| **All** | **4724** | **5249** | **208** | **27** | **552** | **16.66 %** |

34 of the 787 errors come from digit forms the normalisation leaves as written (lectures 03, 04 and 05).

## Read the figure with this

**552 of the 787 errors are insertions** (extra words), mostly in lectures 01 and 03. **The cause is not known.**
Repeated transcript segments do not explain it: 4, 3, 0, 1 and 0 segments per lecture repeat an earlier one. One
possibility, not checked, is that the reference transcripts leave out restarts or remarks that were spoken. The
reference transcripts were not changed. If they are found to be incomplete, they are corrected in a separate change
and the run is repeated.

## Run

| Field | Value |
|---|---|
| Date, operator | 28 December 2026, the Video owner |
| Engine, model, version | whisper.cpp `v1.9.6` (`96ec4d9`), `ggml-small.en` |
| Settings | language `en`, 4 threads, other settings at the server's defaults (decision 0031) |
| Hardware | lab `tools` VM, CPU only, speech container with 4 CPUs and 3 GiB |
| Data | B8.5, all five lectures; the SHA-256 of each recording matched the inventory |
| Transcription | `model_interface.transcribe` in the Video worker on 16 kHz mono audio, by a small script outside the job queue; about 10 minutes for the five recordings |
| Scoring | `speech_eval`, mode `official`, normaliser `official-v1`, repository commit `b5c05b2` |
| Where the audio went | the lab speech service only; the temporary copies in the worker were deleted after each lecture |
| What is kept | the model's transcripts stay on the lab, outside Git; the original recordings are kept (decision 0011) |

## Approvals

| Item | Reference |
|---|---|
| Normalisation rules | decision 0002 section 7.7; peer confirmation on [issue #112](https://github.com/narenccode/learnops/issues/112#issuecomment-8147046490) |
| Evaluation method | guide, [issue #112](https://github.com/narenccode/learnops/issues/112#issuecomment-7973522385) |
| Speech engine, and audio sent to it | decision 0031 |

## Not measured

The figure with Whisper's English normaliser, the rate with and without domain terms, the rate by accent, word timing
accuracy, and any other model or engine.

**Undo:** revert the pull request that added this record. It changes no code.
