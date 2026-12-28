"""User-facing messages of the model interface (PRD UI-05: what happened, then what to do next).

config.py keeps its own messages next to the rule they explain. No message here may contain
inputs, prompts or model output (PRD B5.3, OPS-04): only task names, versions and schema paths.
"""

from __future__ import annotations

from typing import Final

UNREGISTERED_TASK: Final = "Task '{task}' is not registered. Register it with register_task() before calling run()."
DUPLICATE_TASK: Final = "Task '{task}' is already registered. Task names are unique across LearnOps; pick another."
BAD_TASK_NAME: Final = (
    "Task name '{task}' is not allowed. Use lowercase letters, digits and underscores, "
    "starting with a letter."
)
BAD_TASK_SCHEMA: Final = (
    "The {which} schema of task '{task}' is not a valid JSON Schema ({detail}). Fix the schema "
    "before registering the task."
)
SCHEMA_MISMATCH: Final = (
    "run() was called for task '{task}' with an output_schema that is not the one registered "
    "for it. Pass the registered schema (get_task('{task}').output_schema)."
)
INVALID_INPUT: Final = (
    "The inputs for task '{task}' do not match its input schema ({detail}). Fix the inputs; "
    "nothing was sent to the model."
)
INVALID_OUTPUT: Final = (
    "Task '{task}' returned output that does not match its output schema on both attempts "
    "(last problem: {detail}). Nothing was returned. Try again later or report the prompt "
    "version {prompt_version}."
)
INVALID_META: Final = (
    "The provider '{provider}' produced call metadata that does not match the B5 contract "
    "({detail}). Nothing was returned. This is a bug in the provider code."
)
NO_PROMPT: Final = (
    "No prompt file for task '{task}' in {folder}. Add {folder}/v1.md with a 'prompt_version' "
    "header."
)
BAD_PROMPT_FILE: Final = (
    "Prompt file {path} is not valid: {detail}. Each file starts with a '---' header that "
    "contains 'prompt_version: <task>/v<N>', matching its folder and file name."
)
LOCAL_UNREACHABLE: Final = (
    "The local model endpoint did not answer ({detail}). Check that the lab model service is "
    "running and MODEL_LOCAL_URL is right, then try again."
)
LOCAL_BAD_URL: Final = (
    "MODEL_LOCAL_URL is not usable: it must be an http or https address with no user name, password, "
    "query or fragment. Set it in .env (see .env.example)."
)
HOSTED_UNREACHABLE: Final = (
    "The hosted model API did not answer ({detail}). Check the service status and the hosted "
    "provider's settings, then try again."
)
INVALID_PROVIDER: Final = "{kind} cannot be used as a model provider: {reason}. Build one with create_provider()."
PROVIDER_MISMATCH: Final = (
    "The configured provider is '{configured}' but MODEL_PROVIDER is '{selected}'. LearnOps never "
    "switches provider by itself. Fix the setting, or restart the service with the right provider."
)
PROVIDER_ALREADY_SET: Final = (
    "A different provider is already configured, and it is never replaced silently. Configure "
    "the provider once, when the service starts."
)
PROVIDER_NOT_CONFIGURED: Final = (
    "run() was given a provider that is not the configured one. Services use the provider set "
    "with configure_provider(); passing another is for test runs only. Nothing was sent."
)
CALL_LOGGER_NOT_CONFIGURED: Final = (
    "run() was given a logger that is not the configured one, so the call would miss the shared "
    "log. Services use the logger set with configure_call_logger(). Nothing was sent."
)
IN_MEMORY_LOGGER_TEST_ONLY: Final = (
    "InMemoryCallLogger is for test runs only: its records never reach shared.model_calls. The "
    "PostgreSQL logger is not built yet (design Q36)."
)
BAD_PROVIDER_RESPONSE: Final = (
    "The provider '{provider}' returned something that is not a provider response. This is a bug "
    "in the provider code."
)
HOSTED_VENDOR_UNREACHABLE: Final = (
    "The hosted provider '{vendor}' did not answer ({{detail}}). LearnOps never sends the call to "
    "another provider. Check that provider's status, your key's limits and MODEL_NAME, or choose "
    "another provider with MODEL_HOSTED_VENDOR, then try again."
)
UNKNOWN_HOSTED_VENDOR: Final = "{variable} is '{value}', which is not a supported hosted provider. Set it to one of: {allowed}."
MISSING_SETTING: Final = (
    "{variable} is not set. Set it in the environment (see .env.example)."
)
NO_CALL_LOGGER: Final = (
    "No call logger is configured, so this call could not be logged (PRD B5.3). Nothing was sent "
    "to the model. Call configure_call_logger() when the service starts, with a "
    "PostgresCallLogger for shared.model_calls."
)
FAKE_NOT_SELECTED: Final = (
    "The fake provider was requested but MODEL_PROVIDER is '{value}'. Set MODEL_PROVIDER=fake "
    "in the test run."
)
FAKE_NO_FIXTURE: Final = (
    "The fake provider has no response for task '{task}' with these inputs. Add one with "
    "add_response() in the test."
)

# --- speech interface (PRD B5.4) ---
AUDIO_NOT_READABLE: Final = (
    "The audio file cannot be read: it does not exist, is not a file, or this process may not read "
    "it. Nothing was sent to the speech service. Check the path the caller passed (the file must "
    "be on this host)."
)
SPEECH_BAD_LANGUAGE: Final = "The language must be a non-empty text such as 'en'. Nothing was sent to the speech service."
SPEECH_INVALID_OUTPUT: Final = (
    "The speech service returned a transcript that breaks the B5 contract twice ({problem}). No "
    "transcript is returned. Check the speech provider."
)
SPEECH_TIMES_BACKWARDS: Final = "a segment or word ends before it starts"
# The lab speech service (whisper.cpp server, decision 0031). No message holds the address, the audio path,
# the audio, the transcript or any text the service sent back (PRD B5.3).
SPEECH_LOCAL_SETTING_BAD: Final = (
    "{variable} is not usable: {reason}. Nothing was sent to the speech service. Set it in .env "
    "(see .env.example)."
)
SPEECH_LOCAL_URL_REASON: Final = (
    "it must be an http or https address with a host, and no user name or password"
)
SPEECH_LOCAL_NUMBER_REASON: Final = "it must be a number of seconds above 0"
SPEECH_LOCAL_UNREACHABLE: Final = (
    "The lab speech service could not be reached. Nothing was transcribed. Check that it is running "
    "and that SPEECH_LOCAL_URL names it."
)
SPEECH_LOCAL_TIMEOUT: Final = (
    "The lab speech service did not answer within SPEECH_TIMEOUT_S seconds in total. Nothing was "
    "transcribed. Raise the setting only after checking the service is not stuck."
)
SPEECH_LOCAL_HTTP_STATUS: Final = (
    "The lab speech service refused or failed the request (HTTP {status}). Nothing was transcribed. "
    "Check the service's own log."
)
SPEECH_LOCAL_ANSWER_TOO_BIG: Final = (
    "The lab speech service sent an answer larger than {limit_mb} MB. It was not read. Nothing was "
    "transcribed."
)
SPEECH_LOCAL_BAD_ANSWER: Final = (
    "The lab speech service sent an answer that is not the expected verbose_json ({problem}). Nothing "
    "was transcribed. Check the service version."
)
SPEECH_PROVIDER_PASSED: Final = (
    "A speech provider was passed to transcribe() outside a test run. Services use the provider "
    "named by SPEECH_PROVIDER; passing one is for automated tests only."
)
SPEECH_NO_TRANSPORT: Final = (
    "SPEECH_PROVIDER is '{provider}', but the {provider} speech service is not integrated yet "
    "(ADR 0002, PR #98: the speech service waits for lab facts). Nothing was sent. Use the fake "
    "provider in automated tests only."
)
CALL_NOT_LOGGED: Final = (
    "The {kind} call of task '{task}' could not be written to shared.model_calls ({error}), so its "
    "result is not used (PRD B5.3). Check the database connection and that the shared migrations "
    "have run, then try again."
)
BUDGET_EXCEEDED: Final = (
    "The hosted AI budget is used up: ${spent:.4f} of ${cap:.2f} (MODEL_BUDGET_USD) is spent. "
    "Nothing was sent. Ask the guide to raise the cap, or use the local provider."
)
BUDGET_WOULD_BE_PASSED: Final = (
    "This hosted call could pass the AI budget: ${spent:.4f} is spent, ${in_flight:.4f} is reserved for calls "
    "already running and ${unreconciled:.4f} is held for earlier attempts whose cost was not recorded, and this call "
    "could cost up to ${ceiling:.4f}, against ${cap:.2f} (MODEL_BUDGET_USD). Nothing was sent. Check those attempts "
    "against the provider's bill and clear them, ask the guide to raise the cap, or use the local provider."
)
NO_COST_CEILING: Final = (
    "The most this hosted call can cost is not known, because no prices are set, so the budget cannot "
    "be guarded. Nothing was sent to the model. Set MODEL_PRICE_INPUT_USD_PER_M and "
    "MODEL_PRICE_OUTPUT_USD_PER_M from the provider's price page (see .env.example)."
)
NO_SPEND_SOURCE: Final = (
    "No spend source is configured, so the hosted budget cannot be checked. Nothing was sent to "
    "the model. Call configure_spend_source() when the service starts."
)
SPEND_SOURCE_NOT_CONFIGURED: Final = (
    "run() was given a spend source that is not the configured one. Services use the source set "
    "with configure_spend_source(); passing another is for test runs only. Nothing was sent."
)
SPEND_UNAVAILABLE: Final = (
    "The hosted AI spend could not be read from shared.model_calls ({error}), so the budget cannot "
    "be checked. Nothing was sent to the model. Check the database connection, that the shared "
    "migrations have run and that the service account may call shared.hosted_spend_usd(), then "
    "try again."
)
SPEND_UNRECONCILED: Final = (
    "{count} hosted attempt(s) were logged with an unknown cost, so they may have been billed without the spend "
    "showing it. Nothing was sent to the model. Compare them with the provider's bill, then record a "
    'reconciliation (see the README, "Unknown-cost attempts"), or use the local provider.'
)
SPEND_NOT_A_NUMBER: Final = (
    "shared.hosted_spend_usd() did not return a spend, so the budget cannot be checked. Nothing was "
    "sent to the model. Check that the shared migrations are the current ones, then try again."
)
IN_MEMORY_SPEND_TEST_ONLY: Final = (
    "InMemorySpendSource is for test runs only: it does not read shared.model_calls."
)
USAGE_NOT_REPORTED: Final = (
    "The hosted provider did not report token usage, so the cost of this call cannot be measured "
    "and the budget cannot be guarded. Check that the provider reports usage, then try again."
)
