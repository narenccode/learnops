"""Gateway configuration, read only from environment variables (root CLAUDE.md §2.3).

Every variable is listed in `.env.example`. The one secret read here is the password inside
`GATEWAY_DATABASE_URL`, which is never printed. Launches are checked with Moodle's public keys,
and only the tool's *public* key is loaded.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from lti.gateway.routing import Tool
from lti.launch import Registration

_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})

REQUIRED = (
    "GATEWAY_BASE_URL",
    "LTI_ISSUER",
    "LTI_CLIENT_ID",
    "LTI_DEPLOYMENT_ID",
    "LTI_AUTH_LOGIN_URL",
    "LTI_ACCESS_TOKEN_URL",
    "LTI_PLATFORM_JWKS_URL",
    "VIDEO_APP_URL",
    "GRADING_APP_URL",
)


# OI-06, OI-07 (ADR 0001 section 0): the in-memory store is for local tests and the lab only.
# Tools a site may leave out: without its address a tool is not offered (login and launch say
# "not recognised").
OPTIONAL_DESTINATIONS = {Tool.CHECKER: "CHECKER_APP_URL", Tool.STUDIO: "STUDIO_APP_URL"}

ALLOW_MEMORY_STORE_VARIABLE = "LTI_GATEWAY_ALLOW_MEMORY_STORE_LAB_ONLY"


class GatewayConfigError(Exception):
    """A setting is missing or wrong. The message names it and says what to do."""


@dataclass(frozen=True)
class Platform:
    """The registered Moodle site (B3 §7.1). The issuer is compared exactly as written."""

    issuer: str
    client_id: str
    deployment_ids: frozenset[str]
    auth_login_url: str
    access_token_url: str
    jwks_url: str


@dataclass(frozen=True)
class ToolClient:
    """A tool with its own registration in Moodle (client id and deployment id)."""

    client_id: str
    deployment_ids: frozenset[str]


@dataclass(frozen=True)
class GatewayConfig:
    base_url: str
    platform: Platform
    destinations: Mapping[Tool, str]
    public_key_path: Path | None = None
    allow_memory_store: bool = False
    database_url: str | None = field(default=None, repr=False)  # holds a password
    tool_clients: Mapping[Tool, ToolClient] = field(default_factory=dict)

    def launch_url(self, tool: Tool) -> str:
        """The redirect URI Moodle posts the launch to; register one per tool in Moodle."""
        return f"{self.base_url}/lti/launch/{tool.value}"

    def registrations(self) -> tuple[Registration, ...]:
        """What the launch validator is given. A tool with its own client id may be opened only with
        it; the other tools share the default one."""
        platform = self.platform
        own = frozenset(self.tool_clients)
        shared = Registration(
            issuer=platform.issuer,
            client_id=platform.client_id,
            deployment_ids=platform.deployment_ids,
            auth_login_url=platform.auth_login_url,
            jwks_url=platform.jwks_url,
            launch_urls=frozenset(
                self.launch_url(t) for t in self.destinations if t not in own
            ),
        )
        separate = tuple(
            Registration(
                issuer=platform.issuer,
                client_id=client.client_id,
                deployment_ids=client.deployment_ids,
                auth_login_url=platform.auth_login_url,
                jwks_url=platform.jwks_url,
                launch_urls=frozenset({self.launch_url(tool)}),
            )
            for tool, client in self.tool_clients.items()
        )
        return (shared, *separate)

    @property
    def login_url(self) -> str:
        return f"{self.base_url}/lti/login"

    @property
    def jwks_url(self) -> str:
        return f"{self.base_url}/lti/jwks"


def _https_url(name: str, value: str) -> str:
    """HTTPS is required; plain HTTP is allowed only on this machine, for local development."""
    parts = urlsplit(value)
    local_http = parts.scheme == "http" and parts.hostname in _LOCAL_HOSTS
    if not parts.hostname or not (parts.scheme == "https" or local_http):
        raise GatewayConfigError(
            f"{name} must be a full https:// address (http:// only for localhost). "
            f"Fix it in the environment and start the gateway again."
        )
    if parts.query or parts.fragment:
        raise GatewayConfigError(
            f"{name} must not contain '?' or '#'. Remove that part."
        )
    return value.rstrip("/")


def config_from_env(env: Mapping[str, str]) -> GatewayConfig:
    missing = [name for name in REQUIRED if not env.get(name, "").strip()]
    if missing:
        raise GatewayConfigError(
            "Missing setting(s): "
            + ", ".join(missing)
            + ". Copy them from .env.example and fill them in from Moodle's tool "
            "'View configuration details' page."
        )
    deployments = frozenset(
        p.strip() for p in env["LTI_DEPLOYMENT_ID"].split(",") if p.strip()
    )
    platform = Platform(
        # Kept exactly as written: B3 §7.1 matches the issuer with no normalisation.
        issuer=env["LTI_ISSUER"],
        client_id=env["LTI_CLIENT_ID"].strip(),
        deployment_ids=deployments,
        auth_login_url=_https_url(
            "LTI_AUTH_LOGIN_URL", env["LTI_AUTH_LOGIN_URL"].strip()
        ),
        access_token_url=_https_url(
            "LTI_ACCESS_TOKEN_URL", env["LTI_ACCESS_TOKEN_URL"].strip()
        ),
        jwks_url=_https_url(
            "LTI_PLATFORM_JWKS_URL", env["LTI_PLATFORM_JWKS_URL"].strip()
        ),
    )
    destinations = {
        Tool.VIDEO: _https_url("VIDEO_APP_URL", env["VIDEO_APP_URL"].strip()),
        Tool.GRADING: _https_url("GRADING_APP_URL", env["GRADING_APP_URL"].strip()),
    }
    for tool, name in OPTIONAL_DESTINATIONS.items():
        if value := env.get(name, "").strip():
            destinations[tool] = _https_url(name, value)
    key_path = env.get("LTI_PUBLIC_KEY_PATH", "").strip()
    tool_clients = _tool_clients(env, destinations)
    return GatewayConfig(
        base_url=_https_url("GATEWAY_BASE_URL", env["GATEWAY_BASE_URL"].strip()),
        platform=platform,
        destinations=destinations,
        public_key_path=Path(key_path) if key_path else None,
        tool_clients=tool_clients,
        allow_memory_store=env.get(ALLOW_MEMORY_STORE_VARIABLE, "").strip().lower()
        == "true",
        database_url=env.get("GATEWAY_DATABASE_URL", "").strip() or None,
    )


def _tool_clients(
    env: Mapping[str, str], destinations: Mapping[Tool, str]
) -> dict[Tool, ToolClient]:
    """`LTI_CLIENT_ID_<TOOL>` and `LTI_DEPLOYMENT_ID_<TOOL>`, for a tool registered on its own."""
    found: dict[Tool, ToolClient] = {}
    for tool in Tool:
        client_name = f"LTI_CLIENT_ID_{tool.name}"
        deployment_name = f"LTI_DEPLOYMENT_ID_{tool.name}"
        client_id = env.get(client_name, "").strip()
        deployments = frozenset(
            p.strip() for p in env.get(deployment_name, "").split(",") if p.strip()
        )
        if not client_id and not deployments:
            continue
        if tool not in destinations:
            # A setting for a tool the gateway does not send launches to would be ignored in silence.
            raise GatewayConfigError(
                f"{client_name} is set, but {tool.name} has no address. "
                f"Set {OPTIONAL_DESTINATIONS.get(tool, tool.name + '_APP_URL')} too, "
                "or remove the two settings for this tool."
            )
        if not client_id or not deployments:
            raise GatewayConfigError(
                f"{client_name} and {deployment_name} go together: set both or neither. "
                "Copy them from the tool's 'View configuration details' page in Moodle."
            )
        found[tool] = ToolClient(client_id, deployments)
    seen: set[str] = set()
    for client in found.values():
        if client.client_id in seen or client.client_id == env["LTI_CLIENT_ID"].strip():
            raise GatewayConfigError(
                "Two tools use the same client id. Each tool needs its own registration in "
                "Moodle, so give each its own LTI_CLIENT_ID_<TOOL>."
            )
        seen.add(client.client_id)
    return found
