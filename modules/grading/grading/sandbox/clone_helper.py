"""Clone one repository over HTTPS with Dulwich (FR-G-02; grading design 9.2.2 step 3).

This is the only program that runs in the preparation container, the one with a network. It runs
nothing from the repository. The firewall is what really limits where it can connect (design 9.2.4);
the checks here refuse bad input early and give the mentor a reason.

The clone runs in a child process, so the parent can stop it on time or size. The size is polled,
so it can overshoot for a moment; the capped work volume is the backstop.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import multiprocessing
import os
import shutil
import stat
import sys
import time
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from multiprocessing.connection import Connection
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import urllib3
from dulwich import porcelain
from dulwich.config import ConfigDict

POLL_SECONDS = 0.05


@dataclass(frozen=True)
class CloneLimits:
    timeout_s: float = 120
    max_bytes: int = 200 * 1024 * 1024

    def __post_init__(self) -> None:
        # Checked here so that no caller can hold limits that switch a cap off: a NaN or infinite
        # deadline is never passed.
        if not math.isfinite(self.timeout_s) or self.timeout_s <= 0:
            raise ValueError(
                "the time limit must be a finite number of seconds above 0"
            )
        if self.max_bytes <= 0:
            raise ValueError("the size limit must be above 0")


@dataclass(frozen=True)
class CloneResult:
    ok: bool
    reason: str | None = None
    commit: str | None = None


class _NoRedirects(urllib3.PoolManager):
    """A redirect could point at a host that was never checked, so none is followed."""

    def urlopen(self, method: str, url: str, *args: Any, **kw: Any) -> Any:
        kw["redirect"] = False
        return super().urlopen(method, url, *args, **kw)


def check_url(url: str, allowed_hosts: Sequence[str]) -> str | None:
    """Return why the URL is refused, or None. An allowed host without a port means port 443."""
    if any(c <= " " or c in "\\\x7f" for c in url):
        return "url_not_allowed"
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return "url_not_allowed"
    if parts.scheme != "https" or not parts.hostname:
        return "url_not_allowed"
    if "@" in parts.netloc or parts.query or parts.fragment:
        return "url_not_allowed"
    wanted = (parts.hostname, port or 443)
    for entry in allowed_hosts:
        host, _, entry_port = entry.lower().partition(":")
        if wanted == (host, int(entry_port or 443)):
            return None
    return "host_not_allowed"


def _tree_size(root: Path) -> int:
    total = 0
    for folder, _, files in os.walk(root):
        for name in files:
            try:
                total += os.lstat(os.path.join(folder, name)).st_size
            except OSError:  # Dulwich renames temporary files while we look
                continue
    return total


def _remove(target: Path) -> None:
    def retry(function: Any, path: str, _: BaseException) -> None:
        os.chmod(path, stat.S_IWRITE)  # Git objects are read-only, which stops Windows
        function(path)

    if target.exists():
        shutil.rmtree(target, onexc=retry)


def _clone_child(url: str, target: str, ca_file: str | None, pipe: Connection) -> None:
    # Dulwich writes a log entry signed with the current user, and fails where the user has no name,
    # as in the container. This is the child's own environment.
    os.environ.setdefault("USER", "sandbox")
    try:
        pool = _pool(ca_file)
        transport: dict[str, Any] = {
            "pool_manager": pool
        }  # Dulwich types it as **kwargs
        # An empty config and environment: no user Git settings, URL rewrites or proxies.
        repo = porcelain.clone(
            url,
            target,
            depth=1,
            recurse_submodules=False,
            config=ConfigDict(),
            env={},
            errstream=io.BytesIO(),
            **transport,
        )
        with repo:
            pipe.send(repo.head().decode())
    except Exception:
        # The message could repeat text the server chose, so only the fact of failure goes back.
        pipe.send(None)


def _pool(ca_file: str | None) -> _NoRedirects:
    return _NoRedirects(cert_reqs="CERT_REQUIRED", ca_certs=ca_file, retries=False)


def plan_clone(url: str, target: Path, *, allowed_hosts: Sequence[str]) -> CloneResult:
    """What `--dry-run` reports: the refusals known without touching the network or the disk."""
    refused = check_url(url, allowed_hosts)
    if refused:
        return CloneResult(False, refused)
    if target.exists() or not target.parent.is_dir():
        return CloneResult(False, "clone_failed")
    return CloneResult(True)


def check_clone(
    url: str,
    target: Path,
    *,
    allowed_hosts: Sequence[str],
    limits: CloneLimits,
    ca_file: Path | None = None,
) -> CloneResult:
    """`--check`: the plan, and the repository answers over verified HTTPS. Nothing is fetched."""
    planned = plan_clone(url, target, allowed_hosts=allowed_hosts)
    if not planned.ok:
        return planned
    try:
        response = _pool(str(ca_file) if ca_file else None).request(
            "GET",
            url.rstrip("/") + "/info/refs?service=git-upload-pack",
            timeout=urllib3.Timeout(total=limits.timeout_s),
            preload_content=False,  # only the status is needed
        )
    except urllib3.exceptions.TimeoutError:
        return CloneResult(False, "clone_timeout")
    except (urllib3.exceptions.HTTPError, OSError):
        return CloneResult(False, "clone_failed")
    response.close()
    return (
        CloneResult(True)
        if response.status == 200
        else CloneResult(False, "clone_failed")
    )


def clone_repository(
    url: str,
    target: Path,
    *,
    allowed_hosts: Sequence[str],
    limits: CloneLimits,
    ca_file: Path | None = None,
) -> CloneResult:
    """Clone `url` into `target`, which must not exist. A failed clone leaves nothing there."""
    refused = check_url(url, allowed_hosts)
    if refused:
        return CloneResult(False, refused)
    if target.exists():
        return CloneResult(False, "clone_failed")

    context = multiprocessing.get_context("spawn")
    receive, send = context.Pipe(duplex=False)
    child = context.Process(
        target=_clone_child,
        args=(url, str(target), str(ca_file) if ca_file else None, send),
        daemon=True,
    )
    deadline = time.monotonic() + limits.timeout_s
    child.start()
    send.close()
    reason: str | None = None
    while child.is_alive() and reason is None:
        if time.monotonic() > deadline:
            reason = "clone_timeout"
        elif _tree_size(target) > limits.max_bytes:
            reason = "repo_too_large"
        else:
            child.join(POLL_SECONDS)
    if reason:
        child.kill()
    child.join()

    commit: str | None = None
    if reason is None:
        try:
            commit = receive.recv()
        except EOFError:
            commit = None
        if _tree_size(target) > limits.max_bytes:
            reason = "repo_too_large"
        elif commit is None:
            reason = "clone_failed"
    receive.close()

    if reason:
        _remove(target)
        return CloneResult(False, reason)
    return CloneResult(True, commit=commit)


CONFIG_KEYS: dict[str, type] = {
    "allow-host": str,  # one host, or several separated by commas
    "ca-file": str,
    "timeout-s": str,
    "max-mb": str,
    "dry-run": bool,
    "check": bool,
}


def _apply_config(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Fill what the command line left out from the --config file (decision 0020)."""
    # Imported here so that the sandbox image needs PyYAML only when a config file is used.
    from grading.config import load_config
    from grading.errors import UsageError

    try:
        settings = load_config(args.config, CONFIG_KEYS)
    except UsageError as error:
        parser.error(str(error))
    if not args.allow_host and "allow-host" in settings:
        hosts = str(settings["allow-host"]).split(",")
        args.allow_host = [host.strip() for host in hosts if host.strip()]
    if args.ca_file is None and "ca-file" in settings:
        args.ca_file = Path(str(settings["ca-file"]))
    try:
        if args.timeout_s is None and "timeout-s" in settings:
            args.timeout_s = float(settings["timeout-s"])
        if args.max_mb is None and "max-mb" in settings:
            args.max_mb = int(settings["max-mb"])
    except ValueError:
        parser.error(
            "timeout-s and max-mb in the config file must be numbers, in quotes"
        )
    # A mode chosen on the command line replaces the file's mode, and --no-... switches one off
    # (decision 0020).
    chosen = args.dry_run or args.check
    if args.dry_run is None:
        args.dry_run = not chosen and bool(settings.get("dry-run"))
    if args.check is None:
        args.check = not chosen and bool(settings.get("check"))


def main(argv: Sequence[str] | None = None) -> int:
    defaults = CloneLimits()
    parser = argparse.ArgumentParser(
        description="Clone one repository for the sandbox."
    )
    parser.add_argument("url")
    parser.add_argument("target", type=Path)
    parser.add_argument("--allow-host", action="append")
    parser.add_argument("--ca-file", type=Path)
    parser.add_argument("--timeout-s", type=float)
    parser.add_argument("--max-mb", type=int)
    switch = argparse.BooleanOptionalAction  # also gives --no-dry-run and --no-check
    parser.add_argument(
        "--dry-run", action=switch, help="check the input, change nothing"
    )
    parser.add_argument(
        "--check", action=switch, help="also ask the repository to answer"
    )
    parser.add_argument(
        "--config", type=Path, help="YAML file with these options as keys"
    )
    args = parser.parse_args(argv)
    if args.config is not None:
        _apply_config(parser, args)
    if not args.allow_host:
        parser.error("name at least one host with --allow-host or in the config file")
    if args.dry_run and args.check:
        parser.error("use --dry-run or --check, not both")
    if args.timeout_s is None:
        args.timeout_s = defaults.timeout_s
    if args.max_mb is None:
        args.max_mb = defaults.max_bytes // (1024 * 1024)
    try:
        limits = CloneLimits(args.timeout_s, args.max_mb * 1024 * 1024)
    except ValueError as error:
        parser.error(str(error))

    if args.dry_run:
        result = plan_clone(args.url, args.target, allowed_hosts=args.allow_host)
    else:
        run = check_clone if args.check else clone_repository
        result = run(
            args.url,
            args.target,
            allowed_hosts=args.allow_host,
            limits=limits,
            ca_file=args.ca_file,
        )
    print(json.dumps(asdict(result)))
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
