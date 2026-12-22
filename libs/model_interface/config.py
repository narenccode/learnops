"""Provider selection from environment variables (PRD B5.2, B5.4).

The fake provider calls no model, so a fake result reaching a mentor would look like a real draft.
The guide's rule (docs/decisions/0001-b5-model-interface-v1.md): fake is refused unless the
test-only setting is on, and that setting is refused in the lab and in production. An unset
LEARNOPS_ENV counts as "not test", so a forgotten variable can never let fake through.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, Literal, get_args

Provider = Literal["local", "hosted", "fake"]
ProviderVariable = Literal["MODEL_PROVIDER", "SPEECH_PROVIDER"]

PROVIDERS: Final[tuple[Provider, ...]] = get_args(Provider)
ENVIRONMENTS: Final = ("test", "lab", "production")
ENV_VARIABLE: Final = "LEARNOPS_ENV"
ALLOW_FAKE_VARIABLE: Final = "MODEL_ALLOW_FAKE"
TEST_ENVIRONMENT: Final = "test"
TIMEOUT_VARIABLE: Final = "MODEL_TIMEOUT_S"
DEFAULT_MODEL_TIMEOUT_S: Final = (
    120.0  # starting value from design §6.3; the lab value is set in .env
)

# User-facing messages (PRD UI-05): what happened, then what to do next.
UNKNOWN_PROVIDER: Final = (
    "{variable} is '{value}', which is not a provider. Set it to one of: {allowed}."
)
UNKNOWN_ENVIRONMENT: Final = "LEARNOPS_ENV is '{value}', which is not an environment. Set it to one of: {allowed}."
BAD_FLAG: Final = "MODEL_ALLOW_FAKE is '{value}'. Set it to 'true' or 'false'."
FAKE_FLAG_OUTSIDE_TESTS: Final = (
    "MODEL_ALLOW_FAKE is on but LEARNOPS_ENV is '{env}'. The fake provider is for automated "
    "tests only: remove MODEL_ALLOW_FAKE here, or set LEARNOPS_ENV=test in a test run."
)
BAD_TIMEOUT: Final = (
    "MODEL_TIMEOUT_S is '{value}', which is not usable: it must be a number of seconds above 0. "
    "Set it in .env (see .env.example)."
)
FAKE_NOT_ALLOWED: Final = (
    "{variable} is 'fake', but the fake provider is turned off. Use 'local' or 'hosted', or, "
    "in an automated test run only, set LEARNOPS_ENV=test and MODEL_ALLOW_FAKE=true."
)


class ConfigError(ValueError):
    """The provider configuration is invalid; the service must not start with it."""


def fake_provider_allowed(env: Mapping[str, str]) -> bool:
    """True only with LEARNOPS_ENV=test and MODEL_ALLOW_FAKE=true.

    Raises ConfigError for an unknown environment or flag value, and when the flag is on outside
    tests, so a lab or production service refuses to start instead of quietly ignoring it.
    """
    environment = env.get(ENV_VARIABLE, "").strip()
    if environment and environment not in ENVIRONMENTS:
        raise ConfigError(
            UNKNOWN_ENVIRONMENT.format(
                value=environment, allowed=", ".join(ENVIRONMENTS)
            )
        )
    flag = env.get(ALLOW_FAKE_VARIABLE, "false").strip().lower()
    if flag not in ("true", "false"):
        raise ConfigError(BAD_FLAG.format(value=flag))
    if flag == "true" and environment != TEST_ENVIRONMENT:
        raise ConfigError(FAKE_FLAG_OUTSIDE_TESTS.format(env=environment or "unset"))
    return flag == "true"


def provider_from_env(env: Mapping[str, str], variable: ProviderVariable) -> Provider:
    """The provider named by MODEL_PROVIDER or SPEECH_PROVIDER, after the fake-provider rule."""
    allow_fake = fake_provider_allowed(env)
    value = env.get(variable, "").strip()
    for provider in PROVIDERS:
        if value == provider:
            if provider == "fake" and not allow_fake:
                raise ConfigError(FAKE_NOT_ALLOWED.format(variable=variable))
            return provider
    raise ConfigError(
        UNKNOWN_PROVIDER.format(
            variable=variable, value=value, allowed=", ".join(PROVIDERS)
        )
    )


def model_timeout_from_env(env: Mapping[str, str]) -> float:
    """The total time one model call may take, from MODEL_TIMEOUT_S (seconds), for every provider.

    Total means connect, send, the model's work and the answer together; it is not a socket timeout.
    Unset means the interface's default. A value that is not a finite number above 0 is refused, so a
    service stops at start instead of failing its first call.
    """
    raw = env.get(TIMEOUT_VARIABLE, "").strip()
    if not raw:
        return DEFAULT_MODEL_TIMEOUT_S
    try:
        seconds = float(raw)
    except ValueError:
        raise ConfigError(BAD_TIMEOUT.format(value=raw[:40])) from None
    if not math.isfinite(seconds) or seconds <= 0:
        raise ConfigError(BAD_TIMEOUT.format(value=raw[:40]))
    return seconds


# --- Spend cap (design §4.2; PRD A15.5) -----------------------------------------------------------

BUDGET_VARIABLE: Final = "MODEL_BUDGET_USD"
PRICE_INPUT_VARIABLE: Final = "MODEL_PRICE_INPUT_USD_PER_M"
PRICE_OUTPUT_VARIABLE: Final = "MODEL_PRICE_OUTPUT_USD_PER_M"
TOKENS_PER_PRICE_UNIT: Final = 1_000_000

NOT_SET: Final = "{variable} is not set. Set it in .env (see .env.example)."
BAD_BUDGET: Final = (
    "MODEL_BUDGET_USD is '{value}', which is not usable: it must be a number of US dollars above 0, "
    "the cap the guide set on the hosted key. Set it in .env (see .env.example)."
)
BAD_PRICE: Final = (
    "{variable} is '{value}', which is not usable: it must be a number of US dollars per million "
    "tokens, 0 or more. Set it in .env from the provider's price page (see .env.example)."
)


@dataclass(frozen=True)
class Prices:
    """US dollars per million tokens for the hosted model in use (from the provider's price page)."""

    input_usd_per_m: float
    output_usd_per_m: float

    def cost(self, input_tokens: int, output_tokens: int) -> float:
        """The estimated cost of one call in US dollars. An estimate: the bill is the provider's."""
        return (
            input_tokens * self.input_usd_per_m + output_tokens * self.output_usd_per_m
        ) / TOKENS_PER_PRICE_UNIT


def _number(raw: str) -> float | None:
    try:
        value = float(raw)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


# The most a hosted transport lets the model answer with. Shared with the spend guard, which prices the
# worst case of a call before it is sent (budget.py).
MAX_OUTPUT_TOKENS: Final = 4096


def budget_from_env(env: Mapping[str, str]) -> float:
    """The hosted spend cap in US dollars, from MODEL_BUDGET_USD. Unset or not above 0 is refused.

    The cap is required with the hosted provider, so a hosted call is never sent without one.
    """
    raw = env.get(BUDGET_VARIABLE, "").strip()
    if not raw:
        raise ConfigError(NOT_SET.format(variable=BUDGET_VARIABLE))
    cap = _number(raw)
    if cap is None or cap <= 0:
        raise ConfigError(BAD_BUDGET.format(value=raw[:40]))
    return cap


def prices_from_env(env: Mapping[str, str]) -> Prices:
    """The two prices per million tokens; both are required, because a cost needs both."""
    found: dict[str, float] = {}
    for variable in (PRICE_INPUT_VARIABLE, PRICE_OUTPUT_VARIABLE):
        raw = env.get(variable, "").strip()
        if not raw:
            raise ConfigError(NOT_SET.format(variable=variable))
        price = _number(raw)
        if price is None or price < 0:
            raise ConfigError(BAD_PRICE.format(variable=variable, value=raw[:40]))
        found[variable] = price
    return Prices(found[PRICE_INPUT_VARIABLE], found[PRICE_OUTPUT_VARIABLE])
