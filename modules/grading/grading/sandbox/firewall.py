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


def _is_drop(words: Sequence[str]) -> bool:
    return _value(words, "-j") in ("DROP", "REJECT")


def _replies_only(words: Sequence[str]) -> bool:
    """A rule that only lets through the replies of connections already allowed."""
    states = _value(words, "--ctstate", "--state")
    matches = set(words[2 : words.index("-j")]) - {
        "-m",
        "conntrack",
        "state",
        "--ctstate",
        "--state",
    }
    return (
        states is not None
        and set(states.split(",")) <= {"RELATED", "ESTABLISHED"}
        and matches == {states}
    )


def _clone_chain(rules: Sequence[list[str]]) -> tuple[list[list[str]], bool]:
    """What `CHAIN` lets through, in order: the rules that accept (or return) a new connection before
    the first drop of everything, leaving out any that an earlier drop of the same source shadows. The
    second value says whether there is such a drop of everything.
    """
    permits: list[list[str]] = []
    dropped_sources: set[str | None] = set()
    for words in (w for w in rules if w[1] == CHAIN and ("-j" in w or "-g" in w)):
        target = words.index("-j" if "-j" in words else "-g")
        if _is_drop(words):
            matches = words[2:target]
            if not matches:
                return permits, True
            if len(matches) == 2 and matches[0] == "-s":
                dropped_sources.add(matches[1])
        elif _value(words, "-j") != "LOG" and not _replies_only(words):
            if _value(words, "-s") not in dropped_sources:
                permits.append(words)
    return permits, False


def _is_https_to_one_address(words: Sequence[str]) -> bool:
    return (
        _value(words, "-j") in ("ACCEPT", "RETURN")
        and _value(words, "-p", "--protocol") == "tcp"
        and _value(words, "--dport", "--destination-port", "--dports") == "443"
        and _value(words, "-d") is not None
        and "!" not in words
    )


def _network(text: str | None) -> ipaddress.IPv4Network | ipaddress.IPv6Network | None:
    try:
        return ipaddress.ip_network(text) if text else None
    except ValueError:
        return None


def check_rules(
    text: str, addresses: Sequence[str], subnets: Sequence[str]
) -> Iterator[tuple[str, bool]]:
    """`text` is `iptables -S`; `addresses` are the approved git hosts' configured addresses and
    `subnets` the clone network's own ranges, as Docker reports them.
    """
    rules = [line.split() for line in text.splitlines() if line.startswith("-A ")]
    permits, drops_the_rest = _clone_chain(rules)
    accepted = [w for w in rules if _value(w, "-j") == "ACCEPT"] + [
        w for w in permits if _value(w, "-j") == "RETURN"
    ]
    yield (
        "no outbound firewall rule allows DNS (port 53)",
        bool(rules)
        and not any(_has_port(w, 53) and "input" not in w[1].lower() for w in accepted),
    )
    wanted = {ipaddress.ip_network(a) for a in addresses}
    only_https = all(_is_https_to_one_address(w) for w in permits)
    allowed = {_network(_value(w, "-d")) for w in permits}
    yield (
        "the firewall allows TCP port 443 to the approved addresses and nothing else",
        bool(wanted) and only_https and allowed == wanted,
    )
    sources = {_network(s) for s in subnets} - {None}
    yield (
        "every allow rule takes traffic from the clone network's own range only",
        bool(sources)
        and bool(permits)
        and all(
            "!" not in w and _network(_value(w, "-s", "--source")) in sources
            for w in permits
        ),
    )
    # Forwarded traffic must meet this chain before any other rule can accept it.
    forwarded = [w for w in rules if w[1] == "FORWARD"]
    yield (
        f"forwarded traffic goes to {CHAIN} first, which drops what it does not allow",
        drops_the_rest and bool(forwarded) and forwarded[0][2:] == ["-j", CHAIN],
    )
