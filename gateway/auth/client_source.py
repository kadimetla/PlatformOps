"""Client source for registration rate limiting, with a trusted-proxy policy.

A forwarded header is believed only when the direct peer is a configured
trusted proxy, and then only the right-most entry that is not itself a trusted
proxy counts. In every other case the answer is the peer, which is the stricter
(shared-bucket) result. Unset configuration trusts no proxy.
"""
import ipaddress
from ipaddress import IPv4Network, IPv6Network, ip_address, ip_network

_SETTING = "PLATFORMOPS_TRUSTED_PROXY_CIDRS"
Network = IPv4Network | IPv6Network


def parse_trusted_proxy_cidrs(value: str | None) -> tuple[Network, ...]:
    if value is None or not value.strip():
        return ()
    networks = []
    for part in value.split(","):
        try:
            network = ip_network(part.strip(), strict=True)
        except ValueError:
            raise ValueError(f"{_SETTING} is invalid") from None
        if network.prefixlen == 0:
            raise ValueError(f"{_SETTING} must not trust every address")
        networks.append(network)
    return tuple(networks)


def _address(text: str):
    try:
        address = ip_address(text.strip())
    except ValueError:
        return None
    return address.ipv4_mapped or address if isinstance(address, ipaddress.IPv6Address) else address


def _trusted(address, proxies: tuple[Network, ...]) -> bool:
    return any(address.version == network.version and address in network for network in proxies)


def client_source(peer: str | None, forwarded_for: str | None, proxies: tuple[Network, ...]) -> str | None:
    if peer is None:
        return None
    peer_address = _address(peer)
    if peer_address is None or not _trusted(peer_address, proxies):
        return peer_address.compressed if peer_address is not None else peer
    for entry in reversed((forwarded_for or "").split(",")):
        entry_address = _address(entry)
        if entry_address is None:
            break  # an entry we cannot read cannot be believed
        if not _trusted(entry_address, proxies):
            return entry_address.compressed
    return peer_address.compressed
