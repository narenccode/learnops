# `libs/model_interface`: shared model interface (B5)

Every AI call in LearnOps goes through this library (root `CLAUDE.md` rule 6, PRD C-10). No module
calls a provider SDK directly.

**Status: partial FR-M-01 skeleton.** It is safe to build and test against with the fake provider.
The local transport has been exercised against the lab model with made-up text (21 Dec 2026, see
[Real server integration](#real-server-integration-local-transport-verified-on-the-lab-with-made-up-text-hosted-pending)); real
recordings and real transcripts, and the hosted providers against real APIs, are still unverified. See [Not implemented](#not-implemented). Speech (FR-M-02) is a skeleton too
(see [Speech interface](#speech-interface-fr-m-02-skeleton)): the call, the provider rules and the logging exist and
are mock-tested; no real speech service is called.

Contract: `contracts/model-interface.v1.schema.json`. Guide's decisions:
`docs/decisions/0001-b5-model-interface-v1.md`.

## Calling it

```python
import model_interface as model

spec = model.register_task("my_task", input_schema, output_schema)  # once, at import
result = model.run("my_task", {"text": "..."}, spec.output_schema)

result.data  # validated against the output schema
result.meta  # provider, model, input/output tokens, latency_ms, cost_estimate, prompt_version
```

`run()` does this, in order:

1. Refuses an unregistered task, or an `output_schema` that is not the registered one.
2. Checks the inputs against the input schema. Nothing is sent if they are invalid.
3. Finds the provider and the call logger. With no logger outside a test run, it refuses.
4. Calls the provider, and checks `meta` against the B5 schema.
5. Parses and checks the output. On invalid output it retries **once**, then raises
   `InvalidOutput`. Partial or invalid output is never returned.

A provider failure is not retried. Every error derives from `ModelError`, and error messages never
contain inputs, prompts or model output.

## Architecture

Application code calls one function and names no provider:

```
model.run(task, inputs, output_schema)        runner.py: no provider-specific code
  |  validates inputs, output and metadata; retries invalid output once; logs every attempt
  v
Provider protocol: name, model, complete()    providers/base.py
  |-- FakeProvider                            providers/fake.py (test runs only)
  `-- TransportProvider                       providers/transport.py (shared call and error handling)
        |-- LocalProvider  -> LocalTransport  providers/local.py
        `-- HostedProvider -> HostedTransport providers/hosted.py
```

| Common part | Where | What it does |
|---|---|---|
| Invocation | `Provider.complete(request)` | The one method every provider has |
| Request | `ProviderRequest` | Task, prompt, `prompt_version`, inputs, output schema |
| Response | `ProviderResponse` | Raw text, input and output tokens, `cost_estimate`. Usage is `None` when not reported |
| Errors | `ProviderUnavailable` | Any transport failure or malformed reply, with only the exception's class name |
| Metadata and validation | `run()` | The same B5 `meta` and the same output check for every provider |
| Logging | `CallLogger` | One record per attempt, whichever provider ran |

| Provider | Responsible for | State |
|---|---|---|
| `LocalProvider` | Passing the request and `MODEL_LOCAL_URL` to its transport. Cost is `0.0` | The real transport is `model_transport.LlamaServerTransport` (below). Tested against a fake HTTP server; run against the lab model service on 21 Dec 2026 with made-up text (real transcripts not verified) |
| `HostedProvider` | Passing the request to its transport. Cost is what the transport reports, `None` when it reports nothing, never 0 | Mock-tested. **Real API pending** |
| `FakeProvider` | Deterministic answers and failures for tests | Test runs only |

**Fake restrictions.** It needs `LEARNOPS_ENV=test` and `MODEL_ALLOW_FAKE=true`, and refuses to
initialise in the lab, in production or with `LEARNOPS_ENV` unset. Any object calling itself `fake`
is refused the same way. It is never a fallback.

## Choosing a provider

`MODEL_PROVIDER` picks the provider; `MODEL_NAME` names the model for local and hosted. The resolver
is `create_provider()`.

**Application services must use the configured path.** Build once at start, then only call `run()`:

```python
model.configure_provider(model.create_provider(local_transport=transport))  # at service start
model.configure_call_logger(call_logger)                                    # at service start
result = model.run("my_task", inputs, spec.output_schema)                   # everywhere else
```

Changing from local to hosted is then a setting and a restart, with no application change.

**Injection is for test runs.** With `LEARNOPS_ENV=test`, `run()` accepts any valid `provider=` and
`logger=`. Anywhere else, including with `LEARNOPS_ENV` unset, it refuses before any model call
unless they are the configured ones. So a service set up for local can't silently run on hosted,
or the reverse, and no call can miss the shared log.

- **Unknown names are refused.** `MODEL_PROVIDER` must be `local`, `hosted` or `fake`.
- **Invalid providers are refused.** `configure_provider()` and `run()` check for a callable
  `complete()`, a supported name and a model. A matching name alone isn't enough.
- **No silent replacement.** A provider that differs from `MODEL_PROVIDER` is refused, and so is a
  second provider. If the setting changes while a service runs, `get_provider()` raises instead of
  rebuilding. In tests, call `reset_provider()` between cases.
- **No fallback, ever.** If the selected provider can't be built or reached, the call fails. Local
  never falls back to hosted or fake, and nothing else is tried.
- **Credentials.** A provider never holds one, so it can't reach a `repr()`, a log record or an
  error. Mock transports need none, so no key is required to build `HostedProvider`. The real
  hosted transports take the key from `MODEL_HOSTED_API_KEY` only and refuse to start without one;
  the key lives only inside the provider's SDK client.

## Hosted providers (PRD B5.2; guide, 21 Dec 2026)

`MODEL_PROVIDER=hosted` with `MODEL_HOSTED_VENDOR=gemini`, `groq`, `mistral` or `openrouter`, `MODEL_NAME` (that provider's
model) and `MODEL_HOSTED_API_KEY`. `create_provider()` builds the chosen one
(`hosted_transports.py`) and refuses to start when the vendor is missing or unknown, or the key is
empty. Each uses its official SDK (`google-genai`, `groq`, `mistralai`; OpenRouter documents the `openai` SDK
pointed at `https://openrouter.ai/api/v1`; all Apache-2.0), imported only when chosen,
with the SDK's own retries off: one call is one request. OpenRouter requests also set
`provider.allow_fallbacks=false`, so a provider failure is not routed to another provider. The
prompt is the system instruction, the inputs are the user message (JSON), temperature 0, and JSON
matching the output schema is asked for; the interface still validates it and retries once.

- **No fallback.** A failure says which provider failed and to check it or change
  `MODEL_HOSTED_VENDOR`; the call is never sent to another provider.
- **Cost** is `null` (free keys bill nothing; never 0). Paid use only with the guide's capped key.
- **Data:** only fictional test data (B8.4, t001; never B8.5). What each provider does with it is in
  `docs/data-map.md`. Gemini's free tier lets Google use prompts and answers to improve its products;
  for Groq, turn on zero data retention in the console; for Mistral, turn off "Anonymous improvement
  data" (Admin panel, Privacy); for OpenRouter, turn on the training opt-out and zero data retention
  routing in its privacy settings (separate settings for free and paid models).
- **NOT VERIFIED:** tested with fake SDK clients only; no real key was used.
- **Undo:** set `MODEL_PROVIDER=local` (or unset the hosted settings) and restart.

## Real server integration: local transport verified on the lab with made-up text; hosted PENDING

**Local.** `model_transport.LlamaServerTransport` talks to the lab `llama-server` (decision 0032):
one `POST <MODEL_LOCAL_URL>/v1/chat/completions`, not streaming. The versioned prompt is the system
message and the task inputs are the user message (JSON); `temperature` 0, a fixed `seed`,
`max_tokens` 4096 and the task's output schema as `response_format`. It sends no key, retries nothing and
falls back to nothing: the interface owns the one retry, and the network boundary is the protection.
`create_provider()` uses it when `MODEL_PROVIDER=local` and no transport is passed. Every failure
(unreachable, timed out, an HTTP status, an answer of the wrong shape or over 16 MiB) is a
`ProviderUnavailable` that names only the exception's class, never the address, prompt or answer.
`MODEL_TIMEOUT_S` is enforced as a total deadline across connect, send and the whole answer.
It is tested against a fake HTTP server, and it was run against the real lab model on 21 Dec 2026 with made-up text only
(decision 0032, "Lab evidence"): `video.chapters` wrote a valid `chapters.json` (40 chapters, `--check` exit 0, 696 s) and
`video.summary` a valid `summary.en.md` (201 s), with `MODEL_TIMEOUT_S=3600`. A first chapters call on a repetitive lesson
took 991 s and the interface's own validation refused the draft twice (`chapters_overlap`), so nothing was saved. On the lab
CPU a 30,000-token prompt takes 39 minutes, so `MODEL_TIMEOUT_S` has to be set to 3600 there (default 120).
**Not measured:** real recordings and real transcripts; the quality of the chapters (the model split one chapter per
segment on a lesson of 8 topics).

**Hosted.** Gemini, Groq, Mistral and OpenRouter are built (above), tested with fake SDK clients only
(`tests/test_hosted_transports.py`). Q19 was decided on 21 Dec 2026: free API keys for the demo, three or
four providers chosen by settings, one at a time, no automatic fallback (PRD B5.2). To add another, write a
class with the `complete()` of `HostedTransport` that returns a `TransportReply` and raises on failure. `run()`
and application code don't change. A hosted transport must use the chosen provider's official SDK (PRD B5.2),
with a licence check for each SDK; any paid use stays under the spending cap (PRD A15.5), see "The spending cap" below.

## Adding a task

1. Add a prompt file `prompts/<task>/v1.md`:

   ```text
   ---
   prompt_version: <task>/v1
   ---
   The prompt text.
   ```

   The header must name the file's own folder and version. A published version is never edited;
   a change is a new `v2.md`. The highest version is used.
2. Call `register_task(name, input_schema, output_schema)` once when your module is imported.
   Task names are unique across the repository: lowercase letters, digits and underscores.
   Pass `prompt_dir=` if your module keeps its own prompt folder.

Schemas are JSON Schemas (Draft 2020-12). Root `CLAUDE.md` §6 asks for Pydantic and PRD B5.1 allows
either; this is an open decision for the guide. `prompts/example_echo/` is test-only.

## Testing your module

The fake provider calls no model. It works only with both of these set; anything else refuses,
including `LEARNOPS_ENV` unset:

```bash
LEARNOPS_ENV=test MODEL_ALLOW_FAKE=true MODEL_PROVIDER=fake
```

```python
from model_interface import ProviderUnavailable, get_call_logger, get_provider, run

fake = get_provider()  # one shared fake, so responses set here reach run()
fake.add_response("my_task", {"text": "hi"}, {"answer": "ok"})
fake.add_response("my_task", {"text": "bad"}, "not json", {"answer": "ok"})  # played in order
fake.fail_next(ProviderUnavailable("down"))  # the next call raises this

run("my_task", {"text": "hi"}, spec.output_schema)
get_call_logger().records  # the in-memory log of this test run
```

Reset between tests with `reset_provider()` (`model_interface.providers`) and
`reset_call_logger()` (`model_interface.call_log`).

## Call logging

PRD B5.3: every call logs `meta`, with no raw learner content.

- **One record per attempt, also failed ones:** `ok`, `invalid_output`, `provider_error` or
  `invalid_meta`. A record holds only the task, attempt, outcome and `meta`.
- **Failed attempts have null usage:** `input_tokens`, `output_tokens` and `cost_estimate` are `null`
  because they are not known. They are never written as 0. Invalid output keeps the usage the
  provider reported, because the model did answer.
- **Logging is never skipped.** `run()` uses the logger set with `configure_call_logger()`. In a
  test run with none, it uses an in-memory logger, and a test can pass its own as `logger=`.
  **Anywhere else, including with `LEARNOPS_ENV` unset, it raises `CallLoggerMissing` before any
  model call, and a `logger=` that isn't the configured one is refused.**
- **If the logger itself fails,** that error is raised, so a call that could not be logged never
  returns a result.

`InMemoryCallLogger` is for test runs only, and `configure_call_logger()` refuses it anywhere else:
its records never reach `shared.model_calls`.

**`PostgresCallLogger`** (`postgres_log.py`) is the logger a service configures. It writes one row per
attempt to `shared.model_calls` (migration `libs/db_migrate/migrations/shared/0003_model_calls`):

```python
import os

import psycopg
import model_interface as model

log_connection = psycopg.connect(os.environ["GRADING_DATABASE_URL"], autocommit=True)
model.configure_call_logger(model.PostgresCallLogger(log_connection))   # at service start
```

- **Columns:** `kind`, `task`, `attempt`, `outcome`, `provider`, `model`, `latency_ms`, `cost_estimate`,
  `input_tokens`, `output_tokens`, `prompt_version`, `duration_s`, `created_at`. There is no column for a
  prompt, inputs, model output, an audio path or transcript text, so none can be stored. Unknown usage
  stays `NULL`.
- **The table enforces the kinds:** a model row always has a `prompt_version` and no `duration_s`; a speech
  row has no tokens and no `prompt_version`. Rows are never updated (a trigger refuses it); deleting stays
  possible for the project retention.
- **Give it its own autocommit connection,** so the record of a failed call is kept even when the caller's
  transaction rolls back. It reads no environment and opens no connection itself.
- **If a row cannot be written,** it raises `ModelError` with the error type only (no database text), and
  the call's result is not returned.
- **The row id comes back with the call:** `record()` returns the id of the row it wrote, and `run()`
  and `transcribe()` put the id of the successful attempt's row on their result (`Result.call_id`,
  `Transcript.call_id`), for a consumer that stores it with its result (grading's
  `draft_set.model_call_id`). The logger keeps no state between calls, so concurrent calls through one
  logger never see each other's id. With a logger that gives no ids (the in-memory test logger) it is
  `None`. It is not part of the B5 meta or transcript document.
- **Undo:** the down migration drops the table and every record in it; back it up first.

## Configuration

| Variable | Meaning |
|---|---|
| `LEARNOPS_ENV` | `test`, `lab` or `production`. Unset counts as "not test". |
| `MODEL_PROVIDER` | `local`, `hosted`, or `fake` in test runs only |
| `MODEL_ALLOW_FAKE` | `true` only with `LEARNOPS_ENV=test`; anywhere else the service refuses to start |
| `MODEL_NAME` | The model, for local and hosted. The fake keeps its fixed `fake-model` name. |
| `MODEL_LOCAL_URL` | Local provider endpoint: the address of the lab model service, for example `http://video-model:8080` (no path, key or query) |
| `MODEL_TIMEOUT_S` | The **total** time one model call may take, in seconds, for local and hosted: connect, send, the model's work and the whole answer. Default 120; a value that is not a number above 0 stops the service at start. Not the server's socket timeout. |
| `MODEL_HOSTED_VENDOR` | With `hosted`: `gemini`, `groq`, `mistral` or `openrouter`; no default |
| `MODEL_HOSTED_API_KEY` | With `hosted`: the chosen provider's key; never logged |
| `MODEL_BUDGET_USD` | With `hosted`: the spending cap in US dollars (the guide sets it, PRD A15.5); required, above 0. A hosted call is refused before it is sent when the recorded hosted spend, the calls already running and the most this call can cost would pass it |
| `MODEL_PRICE_INPUT_USD_PER_M`, `MODEL_PRICE_OUTPUT_USD_PER_M` | With `hosted`: the chosen model's price per million input and output tokens, from the provider's price page, 0 or more; set both or neither. Without them a hosted call has no worst-case cost and is refused before it is sent |

No key or token is ever stored in the repository.

## Speech interface (FR-M-02, skeleton)

```python
from model_interface import transcribe

transcript = transcribe(audio_path, language="en")
transcript.segments  # [{start, end, text, words: [{start, end, word}]}]
transcript.meta      # provider, model, duration_s, latency_ms, cost_estimate
```

- The provider is chosen by `SPEECH_PROVIDER`, under the same fake-provider rule as
  `MODEL_PROVIDER`. `hosted` refuses with a clear error until a real hosted speech service is
  integrated (ADR 0002, PR #98); nothing is sent. `fake` is for automated tests only.
- **`local` is the lab whisper.cpp server** (decision 0031, `speech_transport.py`): one `POST <SPEECH_LOCAL_URL>/inference`
  per call, a multipart upload with `response_format=verbose_json`, the language and word times. Standard library only. The
  file is sent in 1 MiB chunks, never read whole, under the neutral name `audio.wav`. Settings: `SPEECH_LOCAL_URL`
  (http or https, no user name or password), `SPEECH_MODEL` (the name stored in `meta.model`, for example `small.en`),
  `SPEECH_TIMEOUT_S` (default 1800) and `SPEECH_CONNECT_TIMEOUT_S` (default 10). **`SPEECH_TIMEOUT_S` is the total time
  of the whole call** (upload, inference and answer), enforced here with a monotonic deadline; it is not the server's own
  600-second socket timeouts, which only limit how long one read or write may wait. An unreachable service, a timeout or
  an HTTP error raises `ProviderUnavailable`; an answer that is not the expected shape raises `InvalidOutput`. There is no
  fallback and no retry in the transport (the interface retries an invalid transcript once). No error holds the address,
  the audio path or anything the service sent back. Tests use a fake HTTP server. **Checked against a real server on 19 December 2026**
  (decision 0031, gate 2 results): a 17.6 s speech clip came back with the expected shape and the time unit is
  seconds. **NOT VERIFIED:** a long real recording and the accuracy of the words. (Design Q19 is the model provider, not the speech service.)
- Before any provider call, the language must be non-empty text and the audio file must exist and
  be readable on this host. The path is never echoed in an error.
- The answer is checked against the B5 transcript schema and the time rule (a segment and a word end
  at or after their start). One invalid answer is retried once; a second raises `InvalidOutput`
  and returns nothing.
- `latency_ms` is measured here, rounded to whole milliseconds. Time order and times past
  `duration_s` are not checked (guide's decisions, `docs/decisions/0001`, rows 10 and 11): sort by
  `start` yourself.
- **Every attempt is logged** (PRD B5.3 "every call"; guide, issue #186, 23 Nov 2026) through the same
  call logger as `run()`: one `CallRecord` with `kind="speech"` and `task="speech_transcribe"` (the table accepts only letters, digits and `_`) per
  attempt, also a failed one. The record holds the transcript meta only (provider, model,
  `duration_s`, `latency_ms`, `cost_estimate`): no audio path, no transcript text, no token counts.
  A provider failure, or a reply whose meta breaks the contract, is logged with the unknown values
  null (never 0). If the logger fails, that error is raised and no transcript is returned. With no
  logger configured outside a test run the call is refused before the provider is called.
  Model records have `kind="model"` (the default), so existing code is unchanged. For
  `shared.model_calls` this means a `kind` column, with the token and `prompt_version` columns
  empty for speech rows (the table is Module 3's, grading design §5.3).
- Not built yet: splitting long audio (checked in the lab with a 90-minute file). **A real call
  still needs a call logger:** outside a test run `transcribe()` refuses when none is configured, and the PostgreSQL
  logger is not built (Q36).

## Not implemented

| Item | Waiting for |
|---|---|
| Real recordings and real transcripts through the local transport (the 21 Dec 2026 lab run used made-up text only). | The peer's confirmation of decisions 0031 and 0032 |
| Real hosted API call. The four hosted transports are tested with fake SDK clients only; no real key has been used. | A free key per provider (guide, 21 Dec 2026) |
| Pydantic models for task schemas | Guide's decision |
| Transport retries | Design proposal only (`docs/design/grading.md` §4.2) |
| The spend source for Video's service account: no `EXECUTE` grant on `shared.hosted_spend_usd()` in Video's role file, and no `configure_spend_source` call in Video's workers | Video's first hosted call; until then a hosted call there is refused (`SpendSourceMissing`) |
| The hosted speech service behind `transcribe()`, and splitting long audio. (The local transport exists; not yet run against the real server.) | ADR 0002 (PR #98) and the lab |

## The spending cap (design §4.2; PRD A15.5, FR-M-03)

- **What it does.** Before each attempt of a hosted call, `run()` asks the configured `SpendSource` for the hosted
  cost recorded so far. If that spend has reached `MODEL_BUDGET_USD`, or the spend, what calls already running in this process
  may still cost, and **the most this call can cost** (its ceiling) would pass it, the call is refused with `BudgetExceeded` and
  **nothing is sent**. Local and fake calls are never checked.
- **The ceiling** is the call's worst case, priced with `MODEL_PRICE_INPUT_USD_PER_M` and `MODEL_PRICE_OUTPUT_USD_PER_M`: the
  UTF-8 bytes of the text the transports send (`request_text.py`, the one place that builds it: system text, user text, and the
  schema a second time because Gemini also sends it as its own field), one token per byte, plus 1024 tokens for the provider's
  message framing, plus the most the model may write (`MAX_OUTPUT_TOKENS`, 4096). A token is never shorter than one byte, so the
  text part is an upper bound; the 1024-token allowance for framing is **an allowance, not a measurement**, and an image or
  other non-text input is not supported. It overestimates, so a call can be refused while the real cost would have fitted. With
  $9.99 spent against a $10 cap, a call whose worst case is $5 is refused. **With no prices set a hosted call is refused before
  it is sent** (`CostCeilingUnknown`): an unknown worst case is never treated as 0.
- **The guide accepted this risk for the study** ([#112, 22 December 2026](https://github.com/narenccode/learnops/issues/112#issuecomment-7942301480)),
  with the cap at **$10** (his maximum is $30): the 1024-token framing allowance is not measured, and calls in other processes can
  pass the cap by up to one worst case each. His condition: measure the framing on the free-key run and record the figure here;
  **if it is larger than the allowance, raise `FRAMING_ALLOWANCE_TOKENS` before the paid run.** **Measured on 23 December 2026** (free key, `gemini-3.5-flash-lite`, made-up text, from a laptop): a request the guard counts as 370 bytes
  was reported by Gemini as **69** input tokens, and one counted as 4,214 bytes as **847**. Both are below the bytes alone, so the
  allowance held with a wide margin and was **not raised**. The hidden framing cannot be separated from the text in such a count, and
  the one-token-per-byte rule overestimates by itself. Limits: two requests, one model, one day; `gemini-3.8-flash` answered 503
  (high demand) and `gemini-2.5-flash` 404 (closed to new users), so neither was measured. Repeat this on the model the study uses
  before the paid run if it is another one.
- **Calls at the same time** in one process each hold their ceiling from the check until the call is logged, so two calls cannot
  both pass a check that their sum would fail. An attempt whose cost is in the call log (an answer, or an answer that failed the
  schema) drops its hold.
- **An attempt whose cost was not recorded stays charged (review on #586).** A request that was sent and came back with no usage, or
  failed with an error that may have come after the provider received it (a timeout, a dropped connection), may have been billed, but
  `shared.model_calls` holds a null cost for it and the spend does not show it. Its **ceiling is kept as "unreconciled"** and added
  to every later check in the same process, so the next call is refused before it is sent when the cap could be passed. **To clear it:**
  compare the attempts logged with an unknown cost against the provider's bill, then call `clear_unreconciled()` (a restart also
  forgets it; the PostgreSQL source of part 2 counts such attempts across processes and restarts). The rule is deliberately
  strict: an error before the request left the machine is charged too, because the SDKs do not say which it was.
- **Cost of a hosted call** is what the transport reports; if it reports none, the token counts times
  `MODEL_PRICE_INPUT_USD_PER_M` and `MODEL_PRICE_OUTPUT_USD_PER_M`. It is an **estimate**: the provider's bill decides. A hosted
  call whose answer reports no usage is refused after it was sent, as a `provider_error` with unknown usage,
  because the cap cannot be guarded on a cost that was not measured. Unknown is never written as 0.
- **It can still overshoot, by a bounded amount.** A call is billed by what it really used, which is at most its ceiling, so one
  call never passes the cap. Calls running in **other processes** are not seen until their cost is recorded, so with several
  workers spend can pass the cap by at most one ceiling for each other process with a call running at that moment. A reservation in
  the database, seen by every process, is a later change (not this one: part 2 only reads the recorded sum).
- **Where the spend comes from.** A service calls `configure_spend_source(...)` once, at start, like the call logger. Outside a
  test run there is no default: with none configured a hosted call is refused with `SpendSourceMissing`. `InMemorySpendSource`
  is for tests and is refused outside a test run.
- **The PostgreSQL source.** `PostgresSpendSource(connection)` runs `SELECT shared.hosted_spend_usd()`. That function (shared
  migration `0004_hosted_spend`) sums `cost_estimate` over every recorded `hosted` attempt, failed ones too, and runs with
  the owner's rights, so a service account that can only insert call records still gets the one number and cannot read any
  cost. Give the source a connection of its own (autocommit), like the call logger. It **fails closed**: a read that fails, or an
  answer that is not a non-negative number, raises `SpendUnavailable` and **nothing is sent**; the message names the error type
  only. Each service's role file must grant `EXECUTE` on the function (Grading's does, `modules/grading/db/grading_app_role.sql`).
- **Unknown-cost attempts (across processes and restarts).** A hosted attempt with an unknown cost adds nothing to the sum, so with
  such rows the recorded spend is less than the bill. `shared.hosted_unreconciled_attempts()` counts them since the last
  reconciliation, and `PostgresSpendSource` asks it first: **while the count is above 0 every hosted call is refused before it is
  sent** (`UnreconciledSpend`). To clear it, an operator (the account that owns the shared schema, not a service) compares those
  attempts with the provider's bill and then records a reconciliation, which clears the attempts logged before it:
  `INSERT INTO shared.hosted_reconciliation (note) VALUES ('checked against the provider bill');` Undo: delete that row. There is
  no command for this yet. The refusal is strict on purpose: an error before the request left the machine looks the same as one
  after. The sum has no time window: it is the whole study's spend, until the call records are removed by retention.
- **Check it.** `python -m grading.worker draft --check` with `MODEL_PROVIDER=hosted` asks the database whether the account may
  call the function, without calling a model.
- **Undo.** To stop using the cap's database side: revert shared migration `0004` (`db_migrate down`; run Grading's
  `grading_app_role_undo.sql` first, which takes the grants away; the migration also removes `shared.hosted_reconciliation`). A service that still configures the source then refuses every
  hosted call. To avoid hosted calls altogether, use the local provider; the settings above are ignored with it.
