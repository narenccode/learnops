# 0033. The hosted model provider for the comparison study (Q19): options, cost estimate and what is asked of the guide

**Date:** 2026-12-21
**Status:** **Decided** by the guide on 21 December 2026 (his answers, posted in [issue #112](https://github.com/narenccode/learnops/issues/112): [7896042805](https://github.com/narenccode/learnops/issues/112#issuecomment-7896042805) and [7896217459](https://github.com/narenccode/learnops/issues/112#issuecomment-7896217459)). The owner's choice within them is Gemini, posted in [7937625118](https://github.com/narenccode/learnops/issues/112#issuecomment-7937625118) on 22 December 2026; **the guide has not answered that choice yet, and the paid key has not been sent**, so no paid call has been made. Nothing below "Decision" is changed except where it says so; the options, the estimate and the proposal stay as the record of what was asked.
**Scope:** the hosted side of the local-versus-hosted comparison (FR-M-03, G-10) and any later hosted use of the model interface. The local model is not in question: it is decision 0032.
**Number:** 0033 (0032 is the last number on `main`).
**Requirements:** PRD B5.2, FR-M-01, FR-M-03, SEC-07, OPS-11, C-11, A15.5; design `docs/design/grading.md` Q19, Q48, §11.2, §12.5.
**Contracts touched:** none.

## Context

- PRD B5.2: the `hosted` provider is one hosted LLM API at a time, chosen from the supported providers by settings, through that provider's official SDK, with no automatic fallback (guide, 21 December 2026).
- `libs/model_interface/hosted_transports.py` already has the transports for four providers, chosen by `MODEL_HOSTED_VENDOR`: `gemini`, `groq`, `mistral`, `openrouter`. Choosing one is configuration, not code. Cost is reported as `None`, never 0 (free tiers bill nothing; a paid key is capped by the guide).
- PRD A15.5: the guide provides a hosted-API key with a spending cap for the comparison study.
- The local model is Qwen2.5-7B-Instruct on a llama.cpp server (decision 0032, Apache-2.0).
- The comparison set B8.6 has six items (two chapters, two summaries, one grading draft, one practice draft), run on the local model and on the hosted one with the same prompts (module rule 7).

## Decision (guide, 21 December 2026)

1. **The cap is $30 at most; the guide mandates no model.** The owners choose the provider and the model. The key comes from the guide (PRD A15.5). `MODEL_BUDGET_USD` is 30 or lower.
2. **For the demo, free keys.** The $30 cap stays the maximum for any paid use later.
3. **Nothing hard-coded.** Provider and model are settings (`MODEL_PROVIDER=hosted`, `MODEL_HOSTED_VENDOR`, `MODEL_NAME`; the key from the environment only). **One provider at a time**, three or four supported, **no automatic fallback**: a failed provider is a clear error that names the provider and the setting to change. No screen for typing keys.
4. **The contract value stays `hosted`**; the vendor is a setting and the model is in `model_name`. The PRD B5.2 sentence and the contract description were changed to say so ([#547](https://github.com/narenccode/learnops/pull/547)).
5. **Data:** only fictional test data goes to a hosted provider (B8.4 and `t001`). **B8.5 never** (decision 0011). Each provider's data terms are in the data map (SEC-07).

**The owner's choice within the decision (22 December 2026):** Gemini, through `google-genai`; model **`gemini-3.8-flash`**, whose API model ID is still to be checked against Google's current list on the day of use (**unverified**). The demo uses a free key. The comparison study (FR-M-03) uses the same provider on a paid key capped at **$10**, once the guide sends it.

**What this changes in the proposal below:**
- Question 4 and the "free key must not be used for `t002`" line: `t002` is a real B8.5 transcript, so it is **never** sent to a hosted API. The two items built on it (`ch-002`, `su-002`) run on the local model only, and the report says so. The free key is acceptable because only fictional test data goes to it, and that is also why B8.5 stays out.
- The price: `gemini-3.8-flash` is $0.75 / $3.75 until 31 December 2026 and $1.50 / $7.50 from 1 January 2027 (page read 21 December). The estimate for one run (about $0.07 at the 2027 price) is unchanged and is still under the $10 cap.
- The proposed providers (Mistral Small 4, `gpt-oss-120b`), the second size-matched model and the $10 figure are the owner's earlier proposal. The guide chose none of them; the $10 cap is now the owner's own figure under his $30 maximum.
- The SDK licence (question 5): `google-genai` must be checked at its pinned version and recorded. The pull request that added the transport records the licences of the SDKs it pinned; this record does not repeat them.

## Options

Prices are USD per 1,000,000 tokens, standard (not batch) requests, input / output, **read from each provider's official page on 21 December 2026**. The pages show no update date. Model names are copied as the pages write them (a display name is not always the API model ID: check the ID before use).

| Provider | Model (as on the page) | Input / output | Notes |
|---|---|---|---|
| Mistral | Mistral Small 4 | 0.15 / 0.60 | |
| Mistral | Ministral 3 (8B) | 0.15 / 0.15 | The size nearest the local model |
| Mistral | Mistral Large 4 | 0.70 / 2.10 | Upper end |
| Groq | `openai/gpt-oss-20b` | 0.17 / 0.36 | |
| Groq | `openai/gpt-oss-120b` | 0.33 / 0.71 | The page lists the Llama models as "ContactSales", with no price |
| Gemini | `gemini-3.8-flash` | 0.75 / 3.75 until 31 Dec 2026; **1.50 / 7.50 from 1 Jan 2027** | Price doubles within ten days of this record |
| Gemini | `gemini-3.5-flash-lite` | 0.30 / 2.50 | From a summarised part of the page: **unverified** |
| OpenRouter | many | per model and per host | Not read from its official page; prices and data terms differ by model |

## Cost estimate (an estimate, not a measurement)

Method: the real files of B8.6 were measured (the two transcripts are 37,750 and 13,565 characters as JSON; the grading prompt is 1,718 characters). Tokens are estimated at about 3.5 to 4 characters per token. No provider's tokenizer was run. Output tokens are estimated from the length of the expected outputs. Reasoning ("thinking") tokens bill as output and are **not** counted; on a reasoning model they could raise the output cost several times.

| Item | Input tokens | Output tokens |
|---|---|---|
| ch-001, su-001 (transcript t001) | about 11,500 each | about 150 and 250 |
| ch-002, su-002 (transcript t002) | about 4,300 each | about 200 and 250 |
| gd-001 (one grading draft) | about 3,000 | about 800 |
| pr-001 (practice draft) | about 1,500 | about 800 |
| **One run of the whole set** | **about 36,000** | **about 2,500** |

| Model | One run of B8.6 (estimate) | One grading draft |
|---|---|---|
| Ministral 3 (8B) | about $0.006 | about $0.0006 |
| Mistral Small 4 | about $0.007 | about $0.0009 |
| `gpt-oss-120b` | about $0.014 | about $0.0016 |
| Mistral Large 4 | about $0.03 | about $0.004 |
| `gemini-3.8-flash` at the 2027 price | about $0.07 | about $0.011 |

Reading: at this scale the whole study is a few dollars. A 60-submission test split on the dearest option above is under $1; five repeats of both B8.6 and that split is about $3.50. A cap of **$10** would leave room for reruns and for reasoning tokens. This is the owner's judgement; the PRD fixes no amount.

## Data handling (SEC-07)

- The B8.6 input `t002` is a **real** B8.5 lecture transcript (PRD B8.5: lectures are recorded with written consent or openly licensed). The other inputs are fictional.
- Gemini's page says free-plan content is used to improve Google's products and paid-plan content is not. So a **free key must not be used** for `t002`; the study uses the guide's paid, capped key.
- The Mistral and Groq pages that were read **do not state** a training or retention policy. Their terms have not been read for this record.
- OpenRouter's terms are set per model and host; some free models may retain and train on prompts (from its public listings, not checked here). The transport already turns provider fallback off.
- Every hosted call is logged by metadata only (`shared.model_calls`); no prompt text or output is logged (module rule 6).

## Proposal (the owner's, before the decision; see "Decision" above for what the guide decided)

1. **One hosted provider, on the guide's paid and capped key,** for the required same-prompt comparison: Mistral Small 4 or `openai/gpt-oss-120b` (both cheap; their terms must be read first, see "Open points").
2. **Optionally a second, size-matched hosted model** (Ministral 3 8B or `gpt-oss-20b`) as an extra column, so that a result is not only "a larger model is better". It needs the guide's agreement, as does the tuned-prompt column of design Q48.
3. **No real transcript is sent to a hosted API** until the provider's data terms have been read and the guide has agreed (the same rule as decision 0032 uses for its gates).
4. **Run after 1 January 2027 only if the provider is Gemini,** because of the price change; with another provider, the date does not matter.
5. The cap is **$10** unless the guide sets another figure (see the estimate above).

## What the guide decides

| # | Question | Owner's proposal |
|---|---|---|
| 1 | Which provider and model for the required hosted run? | Mistral Small 4 or `gpt-oss-120b` |
| 2 | Is a second, size-matched hosted model allowed as an extra column? | Yes, optional |
| 3 | The spending cap on the key | $10 |
| 4 | Is `t002` (a real transcript) allowed to go to the chosen provider, after its terms are read? | Only after that, and only on the paid key |
| 5 | Is the SDK of the chosen provider accepted under C-11? | To be checked at the pinned version when the choice is made |

## Open points (not verified when this record was written)

- **Terms of use** of Mistral, Groq and OpenRouter: training, retention and region. Not read.
- **Structured output** (JSON schema) on Groq: the page links a separate document that was not read. The model interface needs validated structured output (module rule 6), so a provider that cannot give it is not usable.
- **Free-tier limits** of Groq and Mistral: not stated on the pages read.
- **SDK licences:** the code comments say the `groq` and `mistralai` SDKs are Apache-2.0; none has been rechecked at a pinned tag here, and `google-genai` and `openai` were not checked. Item 5 above stays open until they are.
- **Prices change.** Read the provider's page again on the day the key is created. The Gemini page announces further changes (for 1 and 12 January 2027).
- **The estimate** uses character counts, not a tokenizer, and counts no reasoning tokens.

## Consequences

- Nothing is built or configured by this record (the transports are in `libs/model_interface`, #564 and #566). After the guide decides, setting `MODEL_PROVIDER=hosted`, `MODEL_HOSTED_VENDOR` and `MODEL_NAME` is the whole change, and the key goes only in the environment (never in the repository).
- The data map (`docs/data-map.md`) already lists the four supported providers, what is sent and each one's terms; the operator checks the current terms before use.
- Still open: the guide's reply to the Gemini choice, the paid key, the model ID check and the `google-genai` licence record.

## Sources (read on 21 December 2026)

- Gemini: <https://ai.google.dev/gemini-api/docs/pricing> (redirects to `aistudio.google.com/docs/pricing`; only part of the page was read verbatim)
- Mistral: <https://docs.mistral.ai/inference/pricing>
- Groq: <https://console.groq.com/docs/models>
- OpenRouter: <https://openrouter.ai/collections/free-models>, <https://openrouter.ai/blog/insights/how-much-does-an-ai-token-cost/>
