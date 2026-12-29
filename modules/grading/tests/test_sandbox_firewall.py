"""FR-G-02, SEC-04: `--check` reads `iptables -S` output (documentation addresses)."""

from __future__ import annotations

import pytest

from grading.sandbox.firewall import check_rules

ALLOW = "-A DOCKER-USER -d 192.0.2.7/32 -p tcp -m tcp --dport 443 -j ACCEPT\n"
DROP = "-A DOCKER-USER -j DROP\n"
GOOD = "-P FORWARD DROP\n" + ALLOW + DROP


def _failed(text: str, addresses: tuple[str, ...] = ("192.0.2.7",)) -> list[int]:
    return [i for i, (_, ok) in enumerate(check_rules(text, addresses)) if not ok]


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
    assert _failed(rules) == [1]


def test_a_missing_final_drop_and_empty_input_fail() -> None:
    assert _failed(ALLOW) == [2]
    assert _failed("") == [0, 1, 2]
