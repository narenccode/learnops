# B8.7 Code-similarity calibration set (FR-G-04)

Test data for choosing the code-similarity threshold and `k` (design §3.1, Q68). **Fictional and small:** twelve
invented programs (eight Python, two JavaScript, two CSS) and one invented starter file, written for LearnOps
(Apache-2.0). No learner code, no real course content. Scores on this set describe these generated cases, not
student work: copies made by rule (a renamed or reordered copy) are easier to find than real ones.

## What is stored

Only the programs (`references.py`), the generator (`make_pairs.py`) and `manifest.yaml` with the SHA-256 of
everything the generator writes. The 125 pairs (about 1,000 small files) are made on demand, so the
repository holds no copy of them; a test checks that the generator still produces the manifest's digest.

```
python make_pairs.py /path/to/new/folder          # makes the pairs and index.json; the folder must not exist
python make_pairs.py /path/to/new/folder --check  # prints the digest, writes nothing there
```

Undo: delete the folder.

## Classes (25 pairs each: 15 development, 10 test)

| Class | A and B |
|---|---|
| `unrelated` | two repositories of two different programs each, no program in common |
| `boilerplate` | the same starter file and one different program each |
| `renamed` | the same two programs, every identifier changed |
| `reordered` | the same two programs, the functions or rules in another order |
| `partial` | one of two files copied whole, the other file different |

The split is a hash of the seed and the pair id, so it is fixed by `manifest.yaml`. Thresholds are chosen on
the development pairs only. **The test pairs are used once** (done on 29 December 2026, see below), after the thresholds are frozen, with
`python -m grading.similarity.calibrate <folder> --split test --threshold-code T` from `modules/grading`
(`PYTHONPATH=../../libs`); it writes a marker file and refuses a second run.

## Using it

```
python -m grading.similarity.calibrate /path/to/folder                 # development pairs, k 5, 7 and 9
python -m grading.similarity.calibrate /path/to/folder --dry-run       # what it would score; scores nothing
```

The report gives, for each `k`, the score range of each class, the lowest threshold at which no unrelated and no
boilerplate pair is flagged, and the share of copies found at that threshold and at the current default.

## Frozen values (29 December 2026)

Chosen from the **development pairs only**, by the rule in design §3.1 and the guide's decision
([#112, 8169335074](https://github.com/narenccode/learnops/issues/112#issuecomment-8169335074)):

| Setting | Value | Why |
|---|---|---|
| `GRADING_SIMILARITY_K` | 7 | unchanged; k=7 gives the lowest clean threshold between 5 (0.29) and 9 (0.19) without losing a copy class |
| `GRADING_SIMILARITY_WINDOW` | 4 | unchanged |
| `GRADING_SIMILARITY_THRESHOLD_CODE` | **0.30** (was 0.5) | lowest clean threshold 0.24, plus a margin of 0.06; the highest unrelated or listed-starter pair scores 0.233 |
| `GRADING_SIMILARITY_THRESHOLD_REPORT` | 0.4 | unchanged and **not calibrated by this set**, which has no report pairs |

At 0.30 on the development pairs, k=7: no unrelated and no starter-file pair is flagged; every renamed (1.0),
reordered (0.879 to 0.987) and partial (0.364 to 0.729) pair is found. A starter file that is not listed scores
0.381 to 0.688, so it must be listed by its hash. The margin is small and the set is made by rule, so real work
may need another value: that is a new, separate run.

**The test pairs were used once, on 29 December 2026,** after the freeze was merged (`main` at `fe84c8df`), with
`--split test --threshold-code 0.30 --k 7`. The result is reported whatever it is
([#112](https://github.com/narenccode/learnops/issues/112#issuecomment-8181639187)):

| Class | Score range (10 pairs each) | Found at 0.30 |
|---|---|---|
| unrelated | 0.016 to 0.174 | none flagged |
| boilerplate (starter listed) | 0.000 to 0.190 | none flagged |
| renamed | 1.000 | 10 of 10 |
| reordered | 0.853 to 0.981 | 10 of 10 |
| partial | 0.276 to 0.795 | **9 of 10** (one scored 0.276, just under 0.30) |

False flags 0, not checked 0. No value was changed in response; another threshold would need a new, separate run.
The pairs are made by rule from twelve invented programs, so copies are easier to find than in real work. The run
wrote a marker file that refuses a second run; the marker lives where the pairs were made, not in this repository.
