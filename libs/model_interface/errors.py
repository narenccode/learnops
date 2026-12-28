"""Typed errors of the model interface (PRD B5.2: "a clear error, never a silent partial result").

Every error derives from ModelError so callers can catch one type. Messages never contain inputs,
prompts or model output (PRD B5.3).
"""

from __future__ import annotations


class ModelError(Exception):
    """Base class of every model-interface error."""


class UnregisteredTask(ModelError):
    """run() or get_task() was called with a task name that is not registered."""


class DuplicateTask(ModelError):
    """A task name was registered twice."""


class InvalidTaskName(ModelError):
    """A task name does not follow the naming rule."""


class SchemaMismatch(ModelError):
    """A task's schema is invalid, or run() got an output_schema that is not the registered one."""


class InvalidInput(ModelError):
    """The inputs do not match the task's input schema; nothing was sent to the model."""


class InvalidOutput(ModelError):
    """The model's output did not match the output schema on both attempts (one retry)."""


class InvalidMeta(ModelError):
    """A provider produced call metadata that does not match the B5 contract."""


class PromptError(ModelError):
    """A prompt file is missing, or its version header does not match its file name."""


class ProviderUnavailable(ModelError):
    """The provider could not be reached, or is not integrated yet."""


class CallLoggerMissing(ModelError):
    """No call logger is configured outside a test run; nothing was sent to the model."""


class AudioNotReadable(ModelError):
    """The audio file does not exist, is not a file, or cannot be read; nothing was sent."""


class BudgetExceeded(ModelError):
    """The hosted spend has reached MODEL_BUDGET_USD; nothing was sent (design §4.2)."""


class CostCeilingUnknown(ModelError):
    """A hosted call has no known worst-case cost (no prices are set); nothing was sent to the model."""


class UnreconciledSpend(ModelError):
    """Hosted attempts were logged with an unknown cost and not yet compared with the provider's bill; nothing was sent."""


class SpendUnavailable(ModelError):
    """The recorded hosted spend could not be read; nothing was sent (design §4.2: fail closed)."""


class SpendSourceMissing(ModelError):
    """No spend source is configured outside a test run; nothing was sent to the model."""
