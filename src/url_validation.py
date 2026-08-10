"""Validates and normalizes user-supplied ad-hoc URLs before any network fetch --
blocks non-http(s) schemes and private/loopback/link-local/reserved/multicast
targets to prevent SSRF against internal services (e.g. cloud metadata
endpoints, admin panels on localhost). Does NOT defend against DNS rebinding
(a hostname resolving differently between this check and the actual fetch) or
against a validated host later redirecting to an internal target (this tool
does not re-validate at each redirect hop or pin the resolved address through
to the actual fetch) -- both accepted limitations for this self-hosted,
single-owner tool, not oversights."""
import ipaddress
import re
import socket
from urllib.parse import urlparse

ALLOWED_SCHEMES = ("http", "https")
_BARE_SCHEME_RE = re.compile(r'^([a-zA-Z][a-zA-Z0-9+.\-]*):(?!\d)')
# Matches hostnames that LOOK like an attempt at a numeric IPv4 literal (all
# digits/dots, optionally hex-prefixed, or a bare integer) but that Python's
# strict ipaddress parser rejects -- e.g. octal octets ("0177.0.0.1"), hex
# octets ("0x7f.0.0.1"), whole-address decimal integers ("2130706433"), or
# shortened dotted forms ("127.1"). A lenient consumer downstream (a browser's
# URL host parser, which Playwright/Chromium use) DOES accept these and
# resolves them differently than socket.getaddrinfo does on this platform --
# confirmed via live reproduction, not theoretical -- so any hostname shaped
# like this must be rejected outright rather than resolved via DNS, closing
# the gap between what this function checks and what actually gets fetched.
_AMBIGUOUS_NUMERIC_HOST_RE = re.compile(r'^(0x[0-9a-fA-F]+|[0-9]+)(\.(0x[0-9a-fA-F]+|[0-9]+)){0,3}$')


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

    if _AMBIGUOUS_NUMERIC_HOST_RE.match(hostname):
        try:
            ipaddress.ip_address(hostname)
        except ValueError:
            raise ValueError(
                f"Ambiguous or non-canonical numeric host format not supported: {hostname!r}. "
                "Use a standard domain name or a plain dotted-decimal/IPv6 address."
            )

    try:
        addr_infos = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        raise ValueError(f"Could not resolve domain: {hostname}")

    for info in addr_infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError(f"Cannot audit internal/private network addresses ({ip}).")

    return candidate
