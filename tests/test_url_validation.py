import socket
from unittest.mock import patch

import pytest

from src.url_validation import validate_public_url


def test_valid_public_url_passes():
    with patch("src.url_validation.socket.getaddrinfo", return_value=[(2, 1, 6, '', ('93.184.216.34', 0))]):
        result = validate_public_url("example.com")
    assert result == "https://example.com"


def test_adds_https_scheme_when_missing():
    with patch("src.url_validation.socket.getaddrinfo", return_value=[(2, 1, 6, '', ('93.184.216.34', 0))]):
        result = validate_public_url("example.com/path")
    assert result == "https://example.com/path"


def test_preserves_explicit_http_scheme():
    with patch("src.url_validation.socket.getaddrinfo", return_value=[(2, 1, 6, '', ('93.184.216.34', 0))]):
        result = validate_public_url("http://example.com")
    assert result == "http://example.com"


def test_rejects_non_http_scheme():
    with pytest.raises(ValueError, match="Unsupported URL scheme"):
        validate_public_url("ftp://example.com")


def test_rejects_javascript_scheme():
    with pytest.raises(ValueError, match="Unsupported URL scheme"):
        validate_public_url("javascript:alert(1)")


def test_rejects_localhost():
    with pytest.raises(ValueError, match="localhost"):
        validate_public_url("localhost")


def test_rejects_url_with_no_hostname():
    with pytest.raises(ValueError, match="must include a domain"):
        validate_public_url("https:///path")


def test_rejects_unresolvable_domain():
    with patch("src.url_validation.socket.getaddrinfo", side_effect=socket.gaierror("not found")):
        with pytest.raises(ValueError, match="Could not resolve"):
            validate_public_url("this-domain-does-not-exist-xyz.invalid")


def test_rejects_private_ip_target():
    with patch("src.url_validation.socket.getaddrinfo", return_value=[(2, 1, 6, '', ('10.0.0.5', 0))]):
        with pytest.raises(ValueError, match="internal/private"):
            validate_public_url("internal.example.com")


def test_rejects_loopback_ip_target():
    with patch("src.url_validation.socket.getaddrinfo", return_value=[(2, 1, 6, '', ('127.0.0.1', 0))]):
        with pytest.raises(ValueError, match="internal/private"):
            validate_public_url("sneaky.example.com")


def test_rejects_link_local_metadata_ip_target():
    with patch("src.url_validation.socket.getaddrinfo", return_value=[(2, 1, 6, '', ('169.254.169.254', 0))]):
        with pytest.raises(ValueError, match="internal/private"):
            validate_public_url("metadata.example.com")


def test_accepts_bare_host_and_port_without_scheme():
    with patch("src.url_validation.socket.getaddrinfo", return_value=[(2, 1, 6, '', ('93.184.216.34', 0))]):
        result = validate_public_url("example.com:8080")
    assert result == "https://example.com:8080"


def test_rejects_javascript_scheme_without_slashes():
    with pytest.raises(ValueError, match="Unsupported URL scheme: 'javascript'"):
        validate_public_url("javascript:alert(1)")


def test_rejects_localhost_with_port_as_localhost_not_scheme():
    with pytest.raises(ValueError, match="Cannot audit localhost"):
        validate_public_url("localhost:8080")


def test_rejects_octal_ipv4_disguised_as_public():
    with pytest.raises(ValueError, match="Ambiguous or non-canonical"):
        validate_public_url("0177.0.0.1")


def test_rejects_leading_zero_octet_ipv4():
    with pytest.raises(ValueError, match="Ambiguous or non-canonical"):
        validate_public_url("012.0.0.1")


def test_rejects_hex_octet_ipv4():
    with pytest.raises(ValueError, match="Ambiguous or non-canonical"):
        validate_public_url("0x7f.0.0.1")


def test_rejects_decimal_integer_ipv4():
    with pytest.raises(ValueError, match="Ambiguous or non-canonical"):
        validate_public_url("2130706433")


def test_rejects_shortened_dotted_ipv4():
    with pytest.raises(ValueError, match="Ambiguous or non-canonical"):
        validate_public_url("127.1")


def test_accepts_canonical_dotted_quad_ipv4_and_still_checks_it():
    # A normal, canonical IPv4 literal must still pass through to the
    # private/loopback/etc. check rather than being blocked by the new
    # ambiguous-format guard (which should only reject NON-canonical forms).
    with patch("src.url_validation.socket.getaddrinfo", return_value=[(2, 1, 6, '', ('93.184.216.34', 0))]):
        result = validate_public_url("93.184.216.34")
    assert result == "https://93.184.216.34"


def test_rejects_canonical_private_ipv4_via_normal_path():
    with pytest.raises(ValueError, match="internal/private"):
        validate_public_url("192.168.1.1")


def test_rejects_fullwidth_digit_disguised_octal_ipv4():
    with pytest.raises(ValueError, match="Ambiguous or non-canonical"):
        validate_public_url("０１７７.0.0.1")


def test_rejects_ideographic_full_stop_disguised_octal_ipv4():
    with pytest.raises(ValueError, match="Ambiguous or non-canonical"):
        validate_public_url("0177。0。0。1")


def test_rejects_fullwidth_full_stop_disguised_octal_ipv4():
    with pytest.raises(ValueError, match="Ambiguous or non-canonical"):
        validate_public_url("0177．0．0．1")


def test_normalizes_unicode_dot_equivalents_in_normal_domain_without_breaking_it():
    # A domain using a Unicode dot-equivalent should normalize to its plain-ASCII
    # form and still validate normally (not be rejected as "ambiguous" -- only
    # numeric-looking hosts hit that check).
    with patch("src.url_validation.socket.getaddrinfo", return_value=[(2, 1, 6, '', ('93.184.216.34', 0))]):
        result = validate_public_url("example．com")
    assert result == "https://example.com"


def test_rejects_soft_hyphen_disguised_octal_ipv4():
    with pytest.raises(ValueError, match="Ambiguous or non-canonical"):
        validate_public_url("01\xad77.0.0.1")


def test_rejects_variation_selector_disguised_octal_ipv4():
    with pytest.raises(ValueError, match="Ambiguous or non-canonical"):
        validate_public_url("0177︀.0.0.1")


def test_rejects_zero_width_space_disguised_octal_ipv4():
    with pytest.raises(ValueError, match="Ambiguous or non-canonical"):
        validate_public_url("0177​.0.0.1")


def test_normalizes_idn_domain_without_breaking_it():
    with patch("src.url_validation.socket.getaddrinfo", return_value=[(2, 1, 6, '', ('93.184.216.34', 0))]):
        result = validate_public_url("münchen.de")
    assert result == "https://münchen.de"
