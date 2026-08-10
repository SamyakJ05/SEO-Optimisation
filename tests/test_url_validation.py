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
