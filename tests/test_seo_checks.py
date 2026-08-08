import json
from pathlib import Path
from src.seo_checks import extract_seo_data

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
