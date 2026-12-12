# Shared storage adapter (`libs/media_storage`), FR-V-12

Video and Studio read and write media only through this adapter (one shared library, decided by the guide on
[issue #112](https://github.com/narenccode/learnops/issues/112), 10 December 2026), so a worker can run on another host
and swapping the storage service is configuration, not code (PRD FR-V-12, EXT-04; design Q3 and Q12).
Two backends: a local folder and an S3-compatible bucket (through `boto3`). Keys are relative paths built
with `libs/media_paths` (PRD C-08); full URLs, absolute paths, `..`, backslashes and drive prefixes are refused.

The Video chapters, captions and summary steps use it. Each module passes its own setting prefix.

## Install

`pip install -r requirements.txt` (adds `boto3`). The adapter imports `media_paths`, so `libs` must be on the
path (as in the tests). The Video image copies `libs/media_storage` and `libs/media_paths` (see
`modules/video/Dockerfile`); a module that uses the adapter must copy them into its own image too.

## Configure

Environment variables only (PRD OPS-02), all in `.env.example`. The names are a prefix plus a fixed ending;
Video's prefix is `MEDIA`. Another module passes its own prefix, for example `STUDIO_STORAGE`, and gets its own
root and backend (`STUDIO_STORAGE_ROOT`, and so on). The names are always the prefix plus the fixed ending, so the
backend variable of `STUDIO_STORAGE` is `STUDIO_STORAGE_STORAGE`; leave it unset to use the local backend. `variable_names(prefix)` lists them. The table shows `MEDIA`:

| Variable | Default | Meaning |
|---|---|---|
| `MEDIA_STORAGE` | `local` | `local` or `s3` |
| `MEDIA_ROOT` | `/srv/learnops-media` (prefix `MEDIA` only) | folder of the local backend; any other prefix has **no default** and must set its root |
| `MEDIA_S3_ENDPOINT` | empty | address of the S3-compatible service; empty means Amazon S3 |
| `MEDIA_S3_BUCKET` | none | bucket name (required for `s3`) |
| `MEDIA_S3_REGION` | `us-east-1` | region name (S3-compatible services usually ignore it) |
| `MEDIA_S3_ACCESS_KEY`, `MEDIA_S3_SECRET_KEY` | none | **secrets**, environment only; never in `repr`, logs or messages |

A wrong or missing value is refused with a message that names the variable and says what to set.

## Use

```python
from media_storage.config import StorageSettings, create_store

store = create_store(StorageSettings.from_env(os.environ))  # prefix MEDIA
other = create_store(StorageSettings.from_env(os.environ, prefix="STUDIO_STORAGE"))
store.put_file("courses/intro/01-setup/01-install/video.mp4", Path("/tmp/video.mp4"))
store.list_keys("courses/intro")
```

Methods: `put_file`, `get_file` (stream, never in memory), `put_bytes`, `read_bytes` (small files, size cap),
`exists`, `delete` (safe to repeat), `move`, `list_keys`. `servable(key)` is false for anything under `.pending/`
or `.trash/`: the future media route must check it (design section 9).

Local writes go to a temporary file inside the store and are moved into place in one step. An S3 `move` is a
copy then a delete, not atomic (S3 has no rename).

## Check

```powershell
python -m pytest libs/media_storage/tests
```

Both backends run the same tests. The S3 tests use a fake client (`tests/fake_s3.py`): **NOT VERIFIED
against a real bucket** until one exists in the lab.

## Undo

The adapter keeps no state of its own. To stop using it, stop calling it and revert the `MEDIA_*` settings.
Files already stored stay where they are; removing them is a job for the lesson commands (`video remove`,
retention), which come later.
