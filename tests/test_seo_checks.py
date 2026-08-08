import json
from pathlib import Path
from unittest.mock import MagicMock
from src.seo_checks import extract_seo_data, check_broken_links
from src.policy_checks import check_banned_terms

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name):
    return (FIXTURES / name).read_text()


def test_extract_seo_data_clean_page():
    html = load_fixture("clean_page.html")
    result = extract_seo_data(html, base_url="https://example.com/clean-page")

    assert result["title"] == "Clean Page Example"
    assert result["meta_description"] == "A clean example page for testing."
    assert result["canonical"] == "https://example.com/clean-page"
    assert result["headings"]["h1"] == ["Main Heading"]
    assert result["headings"]["h2"] == ["Sub Heading One", "Sub Heading Two"]
    assert result["headings"]["h3"] == ["Detail Heading"]
    assert result["og_tags"]["og:title"] == "Clean Page Example"
    assert result["twitter_tags"]["twitter:card"] == "summary"
    assert len(result["json_ld"]) == 1
    assert result["json_ld"][0]["error"] is None
    assert result["json_ld"][0]["parsed"]["@type"] == "WebPage"
    assert result["internal_links"] == ["https://example.com/about", "https://example.com/contact"]
    assert result["external_links"] == ["https://external-example.org/page"]
    assert result["images_missing_alt"] == 1
    assert result["has_viewport_meta"] is True
    assert result["word_count"] > 10


def test_extract_seo_data_flags_broken_json_ld():
    html = load_fixture("broken_schema_page.html")
    result = extract_seo_data(html, base_url="https://example.com/broken")

    assert len(result["json_ld"]) == 1
    assert result["json_ld"][0]["parsed"] is None
    assert result["json_ld"][0]["error"] is not None
    assert result["has_viewport_meta"] is False


def test_check_broken_links_mixed_results():
    session = MagicMock()

    ok_response = MagicMock(status_code=200)
    broken_response = MagicMock(status_code=404)

    def head_side_effect(url, timeout, allow_redirects):
        if url == "https://example.com/ok":
            return ok_response
        return broken_response

    session.head.side_effect = head_side_effect

    results = check_broken_links(
        ["https://example.com/ok", "https://example.com/missing"], session=session
    )

    assert results[0] == {"url": "https://example.com/ok", "status": 200, "broken": False, "error": None}
    assert results[1]["status"] == 404
    assert results[1]["broken"] is True


def test_check_banned_terms_finds_exact_matches():
    text = "Our platform integrates with LegacyBrandX for seamless workflows."
    matches = check_banned_terms(text, ["LegacyBrandX"])

    assert len(matches) == 1
    assert matches[0]["term"] == "LegacyBrandX"
    assert "LegacyBrandX" in matches[0]["context"]


def test_check_banned_terms_no_matches():
    text = "Nothing objectionable here."
    matches = check_banned_terms(text, ["LegacyBrandX"])
    assert matches == []
