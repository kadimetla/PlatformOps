"""Trusted-proxy source derivation (compose-browser-gateway-app task 3c.2).

The source feeds registration rate limiting. A forwarded header is believed
only when the direct peer is a configured trusted proxy, and then only the
right-most entry that is not itself a trusted proxy counts. Anything else falls
back to the peer, which is the stricter (shared-bucket) answer.
"""
import pytest

from gateway.auth.client_source import client_source, parse_trusted_proxy_cidrs

PROXIES = parse_trusted_proxy_cidrs("10.0.0.0/8, 192.168.1.5/32")


def test_with_no_proxies_configured_the_peer_is_the_source_and_headers_are_ignored():
    assert client_source("203.0.113.9", "198.51.100.1", ()) == "203.0.113.9"


def test_a_spoofed_header_from_an_untrusted_peer_is_ignored():
    assert client_source("203.0.113.9", "198.51.100.1", PROXIES) == "203.0.113.9"


def test_behind_a_trusted_proxy_the_forwarded_client_is_the_source():
    assert client_source("10.1.2.3", "198.51.100.1", PROXIES) == "198.51.100.1"


def test_two_users_behind_one_trusted_proxy_get_separate_sources():
    first = client_source("10.1.2.3", "198.51.100.1", PROXIES)
    second = client_source("10.1.2.3", "198.51.100.2", PROXIES)

    assert first != second


def test_the_right_most_untrusted_entry_wins_so_a_client_cannot_prepend_its_own():
    # The client sent "1.1.1.1"; the trusted proxy appended the real address.
    assert client_source("10.1.2.3", "1.1.1.1, 198.51.100.7", PROXIES) == "198.51.100.7"


def test_trusted_proxies_in_the_chain_are_skipped():
    assert client_source("10.1.2.3", "198.51.100.7, 10.9.9.9, 192.168.1.5", PROXIES) == "198.51.100.7"


@pytest.mark.parametrize("header", [None, "", "  ", ",", "10.9.9.9", "not-an-ip", "198.51.100.7, garbage"])
def test_a_missing_empty_all_trusted_or_unparseable_header_falls_back_to_the_peer(header):
    assert client_source("10.1.2.3", header, PROXIES) == "10.1.2.3"


def test_an_address_is_normalized_so_spellings_share_one_bucket():
    assert client_source("10.1.2.3", "2001:DB8:0:0:0:0:0:1", PROXIES) == "2001:db8::1"
    assert client_source("10.1.2.3", "::ffff:198.51.100.7", PROXIES) == "198.51.100.7"


def test_a_peer_that_is_not_an_address_is_used_as_is_and_never_trusted():
    assert client_source("testclient", "198.51.100.1", PROXIES) == "testclient"


def test_no_peer_means_no_source():
    assert client_source(None, "198.51.100.1", PROXIES) is None


def test_an_ipv4_mapped_peer_is_matched_against_ipv4_proxies():
    assert client_source("::ffff:10.1.2.3", "198.51.100.1", PROXIES) == "198.51.100.1"


@pytest.mark.parametrize("value", [None, "", "   "])
def test_unset_or_blank_means_no_proxy_is_trusted(value):
    assert parse_trusted_proxy_cidrs(value) == ()


@pytest.mark.parametrize("value", [
    "10.0.0.0/8, nonsense",
    "10.0.0.5/8",          # host bits set: a typo that would silently widen trust
    "300.0.0.0/8",
    "10.0.0.0/8,,",
    "0.0.0.0/0",           # trusts everyone
    "::/0",
])
def test_a_malformed_or_catch_all_setting_stops_startup_without_echoing_it(value):
    with pytest.raises(ValueError) as error:
        parse_trusted_proxy_cidrs(value)

    assert "PLATFORMOPS_TRUSTED_PROXY_CIDRS" in str(error.value)
    assert value.strip() not in str(error.value)
