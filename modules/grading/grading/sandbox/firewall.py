"""`--check`'s reading of the sandbox host's firewall (FR-G-02, SEC-04; design 9.2.4).

Reading the rules needs root and the worker has none, so the maintainer passes them in:
`sudo iptables -S | python -m grading.sandbox --check --firewall-rules -`. Nothing is changed, and no
address is printed. IPv4 only: IPv6 is closed on the host (design 9.2.1).
"""

from __future__ import annotations

import ipaddress
from collections.abc import Iterator, Sequence

CHAIN = "DOCKER-USER"  # where the clone network's rules live, so Docker does not overwrite them


def _value(words: Sequence[str], *flags: str) -> str | None:
    for flag, value in zip(words, words[1:], strict=False):
        if flag in flags:
            return value
    return None


def _has_port(words: Sequence[str], port: int) -> bool:
    listed = _value(words, "--dport", "--dports") or ""
    for item in listed.split(","):
        low, _, high = item.partition(":")
        if low.isdecimal() and int(low) <= port <= int(
            high if high.isdecimal() else low
        ):
            return True
    return False


def check_rules(text: str, addresses: Sequence[str]) -> Iterator[tuple[str, bool]]:
    """`text` is `iptables -S`; `addresses` are the approved git hosts' configured addresses."""
    rules = [line.split() for line in text.splitlines() if line.startswith("-A ")]
    accepted = [w for w in rules if _value(w, "-j") == "ACCEPT"]
    yield (
        "no outbound firewall rule allows DNS (port 53)",
        bool(rules)
        and not any(_has_port(w, 53) and "input" not in w[1].lower() for w in accepted),
    )
    clone = [w for w in accepted if w[1] == CHAIN and _has_port(w, 443)]
    wanted = {ipaddress.ip_network(a) for a in addresses}
    try:
        allowed = {ipaddress.ip_network(_value(w, "-d") or "0.0.0.0/0") for w in clone}
    except ValueError:
        allowed = set()
    yield (
        "the firewall allows port 443 to the approved addresses and to nothing else",
        bool(wanted) and allowed == wanted and not any("!" in w for w in clone),
    )
    yield (
        f"{CHAIN} drops what it does not allow",
        any(
            w[1] == CHAIN and w[2:] in (["-j", "DROP"], ["-j", "REJECT"]) for w in rules
        ),
    )
