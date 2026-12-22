"""model.run(task, inputs, output_schema) (PRD B5.1, B5.2).

Steps: look up the registered task; refuse an output_schema that is not the registered one;
validate the inputs before any provider call; find the provider and the call logger, refusing
before any model call if there is no logger outside a test run; call the provider; parse and
validate the output; on invalid output retry once, then raise InvalidOutput. Partial or invalid
output is never returned.

Every attempt is logged (PRD B5.3), also one that fails: a provider failure and meta that breaks
the B5 contract are recorded with null usage, because the usage is not known (decision record 0001
#1), and then raised. If the logger itself fails, that error is raised too, so a call that could
not be logged never returns a result.

Provider failures are not retried here: transport retries are a design proposal (grading.md §4.2).
A hosted call is checked before each attempt (budget.py): it is refused with BudgetExceeded, before
anything is sent, when the recorded hosted spend, the ceilings held by calls already running in this
process and this call's own worst-case cost (its ceiling) would pass MODEL_BUDGET_USD. The ceiling is
held until the attempt is logged. With no prices set the ceiling is unknown and the call is refused
with CostCeilingUnknown, also before anything is sent.
"""

from __future__ import annotations

import copy
import json
import os
import time
from collections.abc import Mapping
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from typing import Any, Final
from uuid import UUID

from jsonschema import Draft202012Validator

from . import messages
from .budget import Hold, SpendSource, reserved, resolve_spend_source
from .call_log import CallLogger, CallRecord, resolve_call_logger
from .config import budget_from_env
from .errors import (
    CostCeilingUnknown,
    InvalidInput,
    InvalidMeta,
    InvalidOutput,
    ProviderUnavailable,
    SchemaMismatch,
)
from .providers import (
    Provider,
    ProviderRequest,
    ProviderResponse,
    resolve_provider,
)
from .registry import DEFAULT_REGISTRY, Schema, TaskRegistry
from .validation import b5_validator as _meta_validator
from .validation import elapsed_ms as _elapsed_ms
from .validation import first_problem as _problem

MAX_ATTEMPTS: Final = 2  # PRD B5.2: on invalid output, one retry


@dataclass(frozen=True)
class Result:
    # Validated against the task's output schema. repr() leaves it out: it is model output.
    data: Any = field(repr=False)
    meta: dict[str, Any]  # a B5 model_result_meta record (PRD B5.1)
    # The shared.model_calls row of the attempt that produced `data`, when the logger gives ids
    # (PostgresCallLogger), for a consumer that stores it with its result. Not part of B5 meta.
    call_id: UUID | None = None


def _refuse_constant(name: str) -> None:
    """NaN and Infinity are not JSON, though Python's parser accepts them by default."""
    raise ValueError(name)


def _parse_output(text: Any, schema: Schema) -> tuple[Any, str | None]:
    # The provider contract says str. Checked here because json.loads would also accept bytes.
    if not isinstance(text, str):
        return None, "output is not text"
    try:
        data = json.loads(text, parse_constant=_refuse_constant)
    except (ValueError, RecursionError):
        return None, "output is not JSON"
    return data, _problem(Draft202012Validator(schema), data)


def _meta(
    provider: Provider,
    version: str,
    latency_ms: int,
    response: ProviderResponse | None = None,
) -> dict[str, Any]:
    """A B5 meta record. Without a response the usage is not known, so it is null, never 0."""
    return {
        "provider": provider.name,
        "model": provider.model,
        "input_tokens": response.input_tokens if response else None,
        "output_tokens": response.output_tokens if response else None,
        "latency_ms": latency_ms,
        "cost_estimate": response.cost_estimate if response else None,
        "prompt_version": version,
    }


def _settle(held: Hold | None) -> None:
    """The attempt's cost is now in the call log, so its hold can go. Any other way out of an attempt leaves
    the hold charged as unreconciled (budget.py): it may have been billed with no cost on record."""
    if held is not None:
        held.settle()


def run(
    task: str,
    inputs: Mapping[str, Any],
    output_schema: Schema,
    *,
    provider: Provider | None = None,
    registry: TaskRegistry = DEFAULT_REGISTRY,
    logger: CallLogger | None = None,
    spend_source: SpendSource | None = None,
) -> Result:
    """Run one registered task and return validated data with its meta, or raise a ModelError.

    Application services pass neither provider nor logger and get the configured ones; with no
    logger configured outside a test run, the call is refused. Passing a different provider or
    logger is for test runs only, and is refused anywhere else. The logger receives one CallRecord
    per attempt, including failed attempts (meta only).
    """
    spec = registry.get(task)
    if output_schema != spec.output_schema:
        raise SchemaMismatch(messages.SCHEMA_MISMATCH.format(task=task))
    problem = _problem(Draft202012Validator(spec.input_schema), inputs)
    if problem is not None:
        raise InvalidInput(messages.INVALID_INPUT.format(task=task, detail=problem))

    chosen = resolve_provider(provider)
    call_logger = resolve_call_logger(logger)
    # A hosted call is checked against MODEL_BUDGET_USD before each attempt (design §4.2); a local or
    # fake call bills nothing and is never checked. Resolved before any call, so a missing setting or
    # source refuses with nothing sent.
    guarded = chosen.name == "hosted"
    cap = budget_from_env(os.environ) if guarded else 0.0
    spend = resolve_spend_source(spend_source) if guarded else None
    ceiling_of = getattr(chosen, "max_cost_usd", None) if guarded else None
    version = spec.prompt.prompt_version
    request = ProviderRequest(
        task=task,
        prompt=spec.prompt.text,
        prompt_version=version,
        inputs=copy.deepcopy(dict(inputs)),
        output_schema=spec.output_schema,
    )
    for attempt in range(1, MAX_ATTEMPTS + 1):
        # The worst case of this attempt is held against the cap until it is logged (design §4.2).
        hold: AbstractContextManager[Hold | None] = nullcontext()
        if spend is not None:
            ceiling = ceiling_of(request) if ceiling_of is not None else None
            if ceiling is None:
                # An unknown worst case is never treated as 0: nothing is sent (review on #586).
                raise CostCeilingUnknown(messages.NO_COST_CEILING)
            hold = reserved(spend, cap, ceiling)
        with hold as held:
            started = time.perf_counter()
            try:
                response = chosen.complete(request)
                if not isinstance(response, ProviderResponse):
                    raise ProviderUnavailable(
                        messages.BAD_PROVIDER_RESPONSE.format(provider=chosen.name)
                    )
            except Exception:
                meta = _meta(chosen, version, _elapsed_ms(started))
                call_logger.record(CallRecord(task, attempt, "provider_error", meta))
                raise
            latency_ms = _elapsed_ms(started)
            if guarded and response.cost_estimate is None:
                # The cap cannot be guarded on a cost that was not measured (design §4.2).
                call_logger.record(
                    CallRecord(
                        task,
                        attempt,
                        "provider_error",
                        _meta(chosen, version, latency_ms),
                    )
                )
                raise ProviderUnavailable(messages.USAGE_NOT_REPORTED)
            meta = _meta(chosen, version, latency_ms, response)
            meta_problem = _problem(_meta_validator(), meta)
            if meta_problem is not None:
                # The reported usage broke the contract, so it is dropped from the record.
                usage_unknown = _meta(chosen, version, latency_ms)
                call_logger.record(
                    CallRecord(task, attempt, "invalid_meta", usage_unknown)
                )
                raise InvalidMeta(
                    messages.INVALID_META.format(
                        provider=chosen.name, detail=meta_problem
                    )
                )
            data, problem = _parse_output(response.text, spec.output_schema)
            if problem is None:
                call_id = call_logger.record(CallRecord(task, attempt, "ok", meta))
                _settle(held)
                return Result(data=data, meta=meta, call_id=call_id)
            call_logger.record(CallRecord(task, attempt, "invalid_output", meta))
            _settle(held)
    raise InvalidOutput(
        messages.INVALID_OUTPUT.format(
            task=task, detail=problem, prompt_version=version
        )
    )
