"""Validates and normalizes user-supplied ad-hoc URLs before any network fetch --
blocks non-http(s) schemes and private/loopback/link-local/reserved/multicast
targets to prevent SSRF against internal services (e.g. cloud metadata
endpoints, admin panels on localhost). Does NOT defend against DNS rebinding
(a hostname resolving differently between this check and the actual fetch) --
an accepted limitation for this self-hosted, single-owner tool, not an
oversight."""
import ipaddress
import re
import socket
from urllib.parse import urlparse

ALLOWED_SCHEMES = ("http", "https")
_BARE_SCHEME_RE = re.compile(r'^([a-zA-Z][a-zA-Z0-9+.\-]*):(?!\d)')


def validate_public_url(raw_url: str) -> str:
    candidate = raw_url.strip()

    if "://" in candidate:
        parsed = urlparse(candidate)
        if parsed.scheme not in ALLOWED_SCHEMES:
            raise ValueError(f"Unsupported URL scheme: {parsed.scheme!r}. Only http and https are allowed.")
    else:
        # No "scheme://" form present. A bare "host:port" (e.g. "example.com:8080")
        # must NOT be misread as an unsupported scheme -- urlparse would otherwise
        # parse "example.com:8080" as scheme="example.com". Only treat the part
        # before a colon as an explicit (and here, disallowed) scheme when it's NOT
        # immediately followed by a digit, which rules out the host:port shape while
        # still catching javascript:/data:/mailto:-style scheme smuggling.
        scheme_match = _BARE_SCHEME_RE.match(candidate)
        if scheme_match and scheme_match.group(1).lower() not in ALLOWED_SCHEMES:
            raise ValueError(f"Unsupported URL scheme: {scheme_match.group(1)!r}. Only http and https are allowed.")
        candidate = f"https://{candidate}"
        parsed = urlparse(candidate)

    hostname = parsed.hostname
    if not hostname:
        raise ValueError("URL must include a domain.")
    if hostname.lower() == "localhost":
        raise ValueError("Cannot audit localhost.")

    try:
        addr_infos = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        raise ValueError(f"Could not resolve domain: {hostname}")

    for info in addr_infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError(f"Cannot audit internal/private network addresses ({ip}).")

    return candidate
