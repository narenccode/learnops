"""Provider selection (PRD B5.2).

create_provider() builds the provider named by MODEL_PROVIDER. get_provider() returns one shared
provider, which is what run() uses when a call passes none, so the PRD call shape
model.run(task, inputs, output_schema) keeps one fake provider and its responses between calls.

Both read the real process environment through config.provider_from_env, and get_provider() does
so on every call, so the fake-provider rule (decision record 0001 #3) applies to every caller even
after a provider is cached. The hosted transport is built from MODEL_HOSTED_VENDOR and
MODEL_HOSTED_API_KEY (hosted_transports.py); the real local transport is not merged yet.

There is no fallback and no silent switch. Each setting has one branch and nothing here catches a
failure, so if the selected provider cannot be built or reached the call fails. The shared provider
is never replaced behind the caller's back: a provider that disagrees with MODEL_PROVIDER, or a
second one, is refused.

Application services use the configured path: build with create_provider(), set it once at start
with configure_provider(), and call model.run(task, inputs, output_schema). Passing another
provider to run() is for test runs only, and resolve_provider() refuses it anywhere else.
"""

from __future__ import annotations

import os

from .. import messages
from ..call_log import is_test_run
from ..config import (
    PRICE_INPUT_VARIABLE,
    PRICE_OUTPUT_VARIABLE,
    PROVIDERS,
    Prices,
    ConfigError,
    fake_provider_allowed,
    model_timeout_from_env,
    prices_from_env,
    provider_from_env,
)
from .base import Provider, ProviderRequest, ProviderResponse
from .fake import FakeProvider
from .hosted import HostedProvider, HostedTransport
from .local import LocalProvider, LocalTransport
from .transport import TransportError, TransportProvider, TransportReply

__all__ = [
    "FakeProvider",
    "HostedProvider",
    "HostedTransport",
    "LocalProvider",
    "LocalTransport",
    "Provider",
    "ProviderRequest",
    "ProviderResponse",
    "TransportError",
    "TransportProvider",
    "TransportReply",
    "configure_provider",
    "create_provider",
    "ensure_provider",
    "get_provider",
    "reset_provider",
    "resolve_provider",
]

_shared: Provider | None = None


def _invalid(provider: object, reason: str) -> ConfigError:
    return ConfigError(
        messages.INVALID_PROVIDER.format(kind=type(provider).__name__, reason=reason)
    )


def ensure_provider(provider: object) -> Provider:
    """The provider, if it really is one; otherwise ConfigError.

    A name alone proves nothing. The object must have a callable complete(), a supported name and
    a model. One calling itself "fake" also needs a test run, because a look-alike never went
    through FakeProvider's own guard.
    """
    if not isinstance(provider, Provider):
        raise _invalid(provider, "it needs name, model and complete()")
    if not callable(provider.complete):
        raise _invalid(provider, "complete is not callable")
    if provider.name not in PROVIDERS:
        raise _invalid(provider, f"its name must be one of {', '.join(PROVIDERS)}")
    if not isinstance(provider.model, str) or not provider.model.strip():
        raise _invalid(provider, "its model is empty")
    if provider.name == "fake" and not fake_provider_allowed(os.environ):
        raise _invalid(provider, "fake is for automated test runs only")
    return provider


def create_provider(
    *,
    local_transport: LocalTransport | None = None,
    hosted_transport: HostedTransport | None = None,
) -> Provider:
    """The provider named by MODEL_PROVIDER, after the fake-provider rule.

    Only the selected provider's transport is used. Without a hosted transport, the one named by
    MODEL_HOSTED_VENDOR is built with the key from MODEL_HOSTED_API_KEY. `local` uses the real
    llama-server transport (decision 0032) unless a test passes its own.
    """
    selected = provider_from_env(os.environ, "MODEL_PROVIDER")
    if selected == "fake":
        return FakeProvider()
    timeout_s = model_timeout_from_env(os.environ)  # one total time for every provider
    if selected == "hosted":
        vendor = ""
        if hosted_transport is None:
            # Imported here: it imports this package's hosted module.
            from ..hosted_transports import hosted_transport_from_env

            vendor, hosted_transport = hosted_transport_from_env(os.environ)
        return HostedProvider(
            model=os.environ.get("MODEL_NAME", ""),
            transport=hosted_transport,
            timeout_s=timeout_s,
            vendor=vendor,
            prices=_prices_if_set(),
        )
    if local_transport is None:
        # Imported here: the transport module imports this package's TransportError.
        from ..model_transport import LlamaServerTransport

        local_transport = LlamaServerTransport()
    return LocalProvider(
        url=os.environ.get("MODEL_LOCAL_URL", ""),
        model=os.environ.get("MODEL_NAME", ""),
        transport=local_transport,
        timeout_s=timeout_s,
    )


def _prices_if_set() -> Prices | None:
    """The prices from the environment when either is set (then both are required); else None.

    A hosted call with no price and no reported cost is refused by run(), so a service without
    prices cannot spend; a test that injects a transport needs none.
    """
    if any(
        os.environ.get(name, "").strip()
        for name in (PRICE_INPUT_VARIABLE, PRICE_OUTPUT_VARIABLE)
    ):
        return prices_from_env(os.environ)
    return None


def _mismatch(configured: str, selected: str) -> ConfigError:
    return ConfigError(
        messages.PROVIDER_MISMATCH.format(configured=configured, selected=selected)
    )


def configure_provider(provider: Provider) -> None:
    """Set the shared provider once, at service start, for example with create_provider(...).

    Refused: anything ensure_provider() refuses, a provider that disagrees with MODEL_PROVIDER, and
    a different provider when one is already set. Setting the same object again is harmless.
    """
    global _shared
    checked = ensure_provider(provider)
    selected = provider_from_env(os.environ, "MODEL_PROVIDER")
    if checked.name != selected:
        raise _mismatch(checked.name, selected)
    if _shared is not None and _shared is not checked:
        raise ConfigError(messages.PROVIDER_ALREADY_SET)
    _shared = checked


def reset_provider() -> None:
    """Forget the shared provider. For tests only, so it is not exported by model_interface."""
    global _shared
    _shared = None


def get_provider() -> Provider:
    """The shared provider, built on first use; the guard runs on every call.

    A shared provider that no longer matches MODEL_PROVIDER is an error, never a silent rebuild.
    """
    global _shared
    selected = provider_from_env(os.environ, "MODEL_PROVIDER")
    if _shared is None:
        _shared = create_provider()
    elif _shared.name != selected:
        raise _mismatch(_shared.name, selected)
    return _shared


def resolve_provider(provider: Provider | None) -> Provider:
    """The provider for one call.

    Passing one is for tests. Outside a test run a passed provider must agree with MODEL_PROVIDER
    and be the configured object, so a service cannot silently run on anything else.
    """
    if provider is None:
        return get_provider()
    checked = ensure_provider(provider)
    if is_test_run():
        return checked
    selected = provider_from_env(os.environ, "MODEL_PROVIDER")
    if checked.name != selected:
        raise _mismatch(checked.name, selected)
    if checked is not _shared:
        raise ConfigError(messages.PROVIDER_NOT_CONFIGURED)
    return checked
