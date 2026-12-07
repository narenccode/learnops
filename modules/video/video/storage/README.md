# Storage adapter (`modules/video/video/storage`), FR-V-12

The Video module reads and writes media only through this adapter, so a worker can run on another host
and swapping the storage service is configuration, not code (PRD FR-V-12, EXT-04; design Q3 and Q12).
Two backends: a local folder and an S3-compatible bucket (through `boto3`). Keys are relative paths built
with `libs/media_paths` (PRD C-08); full URLs, absolute paths, `..`, backslashes and drive prefixes are refused.

Nothing calls the adapter yet: the upload and processing steps come in later pull requests.

## Install

`pip install -r requirements.txt` (adds `boto3`). The adapter imports `media_paths`, so `libs` must be on the
path (as in the tests). The Docker image of the skeleton does not copy `libs/` yet; do that in the pull
request that makes a service use the adapter.

## Configure

Environment variables only (PRD OPS-02), all in `.env.example`:

| Variable | Default | Meaning |
|---|---|---|
| `MEDIA_STORAGE` | `local` | `local` or `s3` |
| `MEDIA_ROOT` | `/srv/learnops-media` | folder of the local backend |
| `MEDIA_S3_ENDPOINT` | empty | address of the S3-compatible service; empty means Amazon S3 |
| `MEDIA_S3_BUCKET` | none | bucket name (required for `s3`) |
| `MEDIA_S3_REGION` | `us-east-1` | region name (S3-compatible services usually ignore it) |
| `MEDIA_S3_ACCESS_KEY`, `MEDIA_S3_SECRET_KEY` | none | **secrets**, environment only; never in `repr`, logs or messages |

A wrong or missing value is refused with a message that names the variable and says what to set.

## Use

```python
from video.storage.config import StorageSettings, create_store

store = create_store(StorageSettings.from_env(os.environ))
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
python -m pytest modules/video/tests/storage
```

Both backends run the same tests. The S3 tests use a fake client (`tests/storage/fake_s3.py`): **NOT VERIFIED
against a real bucket** until one exists in the lab.

## Undo

The adapter keeps no state of its own. To stop using it, stop calling it and revert the `MEDIA_*` settings.
Files already stored stay where they are; removing them is a job for the lesson commands (`video remove`,
retention), which come later.
