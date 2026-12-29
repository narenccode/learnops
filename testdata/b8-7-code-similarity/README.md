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
the development pairs only. **The test pairs are used once**, after the thresholds are frozen, with
`python -m grading.similarity.calibrate <folder> --split test --threshold-code T` from `modules/grading`
(`PYTHONPATH=../../libs`); it writes a marker file and refuses a second run.

## Using it

```
python -m grading.similarity.calibrate /path/to/folder                 # development pairs, k 5, 7 and 9
python -m grading.similarity.calibrate /path/to/folder --dry-run       # what it would score; scores nothing
```

The report gives, for each `k`, the score range of each class, the lowest threshold at which no unrelated and no
boilerplate pair is flagged, and the share of copies found at that threshold and at the current default.
