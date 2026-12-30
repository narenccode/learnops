"""FR-G-02, SEC-04: `--check` reads `iptables -S` output (documentation addresses)."""

from __future__ import annotations

import pytest

from grading.sandbox.firewall import check_rules

CLONE = "198.51.100.0/24"  # the clone network's range
JUMP = "-A FORWARD -j DOCKER-USER\n"
ALLOW = (
    f"-A DOCKER-USER -s {CLONE} -d 192.0.2.7/32 -p tcp -m tcp --dport 443 -j ACCEPT\n"
)
DROP = "-A DOCKER-USER -j DROP\n"
GOOD = "-P FORWARD DROP\n" + ALLOW + DROP


def _failed(
    text: str,
    addresses: tuple[str, ...] = ("192.0.2.7",),
    jump: str = JUMP,
    subnets: tuple[str, ...] = (CLONE,),
) -> list[int]:
    found = check_rules(jump + text, addresses, subnets)
    return [i for i, (_, ok) in enumerate(found) if not ok]


def test_the_expected_rules_pass() -> None:
    inbound = "-A ufw-user-input -p udp -m udp --dport 53 -j ACCEPT\n"
    assert _failed(GOOD + inbound) == []


@pytest.mark.parametrize(
    "rule",
    [
        "-A ufw-user-output -p udp -m udp --dport 53 -j ACCEPT\n",
        "-A OUTPUT -p tcp -m multiport --dports 22,53 -j ACCEPT\n",
        "-A DOCKER-USER -p udp -m udp --dport 50:60 -j ACCEPT\n",
    ],
)
def test_an_outbound_dns_rule_fails(rule: str) -> None:
    assert _failed(GOOD + rule) == [0]


@pytest.mark.parametrize(
    "rules",
    [
        ALLOW.replace("192.0.2.7", "192.0.2.8") + DROP,  # another address
        ALLOW + ALLOW.replace("192.0.2.7", "198.51.100.1") + DROP,  # one too many
        ALLOW.replace("-d 192.0.2.7/32 ", "") + DROP,  # any address
        ALLOW.replace("-d 192.0.2.7/32", "! -d 192.0.2.7/32") + DROP,
        DROP,  # nothing allowed
    ],
)
def test_allowed_addresses_must_be_the_configured_ones(rules: str) -> None:
    assert 1 in _failed(rules)


def test_a_missing_final_drop_and_empty_input_fail() -> None:
    assert _failed(ALLOW) == [3]
    assert _failed("", jump="") == [0, 1, 2, 3]


SOURCE = f"-s {CLONE}"
REPLIES = "-A DOCKER-USER -m conntrack --ctstate RELATED,ESTABLISHED -j RETURN\n"
ALLOW_RETURN = (
    f"-A DOCKER-USER {SOURCE} -d 192.0.2.7/32 -p tcp -m tcp --dport 443 -j RETURN\n"
)
SOURCE_DROP = f"-A DOCKER-USER {SOURCE} -j DROP\n"


def test_the_shape_used_on_the_sandbox_host_passes() -> None:
    assert _failed(REPLIES + ALLOW_RETURN + SOURCE_DROP + DROP) == []


@pytest.mark.parametrize(
    "rules",
    [
        DROP + ALLOW,  # the drop comes first, so the allow never applies
        SOURCE_DROP + ALLOW_RETURN + DROP,  # shadowed by a drop of the same source
        ALLOW.replace("-p tcp -m tcp", "-p udp -m udp") + DROP,  # not TCP
        ALLOW + ALLOW.replace("-p tcp -m tcp", "-p udp -m udp") + DROP,  # UDP as well
        ALLOW + f"-A DOCKER-USER {SOURCE} -j ACCEPT\n" + DROP,  # everything, no port
        ALLOW + f"-A DOCKER-USER {SOURCE} -j RETURN\n" + DROP,
        ALLOW + "-A DOCKER-USER -m conntrack --ctstate NEW -j ACCEPT\n" + DROP,
        ALLOW.replace("--dport 443", "--dport 440:450") + DROP,
    ],
)
def test_rules_that_do_not_enforce_the_allow_list_fail(rules: str) -> None:
    assert 1 in _failed(rules)


@pytest.mark.parametrize(
    "source",
    [
        "",
        "-s 203.0.113.0/24 ",
        "-s 0.0.0.0/0 ",
        "-s 198.51.0.0/16 ",
        "! -s 198.51.100.0/24 ",
    ],
    ids=["missing", "another network", "any", "too broad", "negated"],
)
def test_the_allow_rule_must_come_from_the_clone_network(source: str) -> None:
    rule = ALLOW.replace(f"-s {CLONE} ", source)
    assert 2 in _failed(rule + DROP)


def test_an_unknown_clone_range_fails() -> None:
    assert _failed(ALLOW + DROP, subnets=()) == [2]


@pytest.mark.parametrize(
    "jump",
    [
        "",  # forwarded traffic never reaches the chain
        "-A FORWARD -j ACCEPT\n" + JUMP,  # accepted before it gets there
        "-A FORWARD -s 203.0.113.0/24 -j DOCKER-USER\n",  # only some traffic is sent there
    ],
)
def test_forwarded_traffic_must_reach_the_chain_first(jump: str) -> None:
    assert _failed(ALLOW + DROP, jump=jump) == [3]
