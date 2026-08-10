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
from urllib.parse import urlparse, urlunparse

import idna

ALLOWED_SCHEMES = ("http", "https")
_BARE_SCHEME_RE = re.compile(r'^([a-zA-Z][a-zA-Z0-9+.\-]*):(?!\d)')
# Matches hostnames that LOOK like an attempt at a numeric IPv4 literal (all
# digits/dots, optionally hex-prefixed, or a bare integer) but that Python's
# strict ipaddress parser rejects -- e.g. octal octets ("0177.0.0.1"), hex
# octets ("0x7f.0.0.1"), whole-address decimal integers ("2130706433"), or
# shortened dotted forms ("127.1"). Applied to the NORMALIZED hostname (see
# _normalize_hostname) so Unicode-disguised forms of these are caught too --
# a lenient consumer downstream (a browser's URL host parser, which
# Playwright/Chromium use) folds Unicode digit/dot variants to ASCII before
# parsing, then accepts these ambiguous forms and resolves them differently
# than socket.getaddrinfo does -- confirmed via live reproduction, not
# theoretical.
_AMBIGUOUS_NUMERIC_HOST_RE = re.compile(r'^(0x[0-9a-fA-F]+|[0-9]+)(\.(0x[0-9a-fA-F]+|[0-9]+)){0,3}$')


def _normalize_hostname(hostname: str) -> str:
    """Applies the real WHATWG/UTS46 host-normalization algorithm (via the
    `idna` library, not a hand-rolled subset) so this check and the eventual
    browser-driven fetch (Playwright/Chromium) agree on what a hostname
    actually is. Two hand-rolled attempts at this (Unicode dot-equivalent
    folding, then adding NFKC digit folding) each closed the specific bypass
    forms they were written for while leaving others open (UTS46's "ignored"
    code points -- e.g. soft hyphen, variation selectors -- which get deleted
    by real UTS46 processing but survive NFKC untouched) -- delegating to a
    spec-compliant implementation closes the whole mechanism instead of
    playing whack-a-mole with individual characters."""
    try:
        return idna.uts46_remap(hostname, std3_rules=False, transitional=False)
    except idna.IDNAError:
        # A hostname the real normalization algorithm itself rejects as
        # malformed is not a hostname a browser would successfully resolve
        # either -- fall through with it unchanged; downstream DNS
        # resolution will fail closed on it just as it would today.
        return hostname


def _rebuild_url_with_host(parsed, new_host: str) -> str:
    netloc = new_host
    if parsed.port:
        netloc = f"{netloc}:{parsed.port}"
    if parsed.username:
        auth = parsed.username
        if parsed.password:
            auth += f":{parsed.password}"
        netloc = f"{auth}@{netloc}"
    return urlunparse(parsed._replace(netloc=netloc))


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

    normalized_hostname = _normalize_hostname(hostname)
    if normalized_hostname.lower() == "localhost":
        raise ValueError("Cannot audit localhost.")

    if _AMBIGUOUS_NUMERIC_HOST_RE.match(normalized_hostname):
        try:
            ipaddress.ip_address(normalized_hostname)
        except ValueError:
            raise ValueError(
                f"Ambiguous or non-canonical numeric host format not supported: {normalized_hostname!r}. "
                "Use a standard domain name or a plain dotted-decimal/IPv6 address."
            )

    try:
        addr_infos = socket.getaddrinfo(normalized_hostname, None)
    except socket.gaierror:
        raise ValueError(f"Could not resolve domain: {normalized_hostname}")

    for info in addr_infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError(f"Cannot audit internal/private network addresses ({ip}).")

    if normalized_hostname != hostname:
        candidate = _rebuild_url_with_host(parsed, normalized_hostname)

    return candidate
