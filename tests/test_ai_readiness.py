from pathlib import Path
from bs4 import BeautifulSoup
from src.ai_readiness import analyze_js_shell, parse_robots_for_ai_crawlers, validate_sitemap

FIXTURES = Path(__file__).parent / "fixtures"

RAW_SHELL_HTML = '<html><body><div id="root"></div><script src="/app.js"></script></body></html>'


def test_analyze_js_shell_flags_shell_page():
    rendered_html = (FIXTURES / "js_shell_rendered.html").read_text()
    rendered_text = BeautifulSoup(rendered_html, "lxml").find("body").get_text(strip=True)
    raw_text = BeautifulSoup(RAW_SHELL_HTML, "lxml").find("body").get_text(strip=True)

    result = analyze_js_shell(raw_text, rendered_text)

    assert result["is_js_shell"] is True
    assert result["raw_length"] < result["rendered_length"]
    assert result["ratio"] < 0.10


def test_analyze_js_shell_passes_normal_page():
    rendered_text = "Full page content that is present in both raw and rendered versions of this page. This is a normal web page with server-rendered HTML that does not rely on JavaScript execution to display its content. The same text appears in the raw HTML response and in the rendered output, indicating a properly formatted static or server-side rendered page."
    raw_text = rendered_text

    result = analyze_js_shell(raw_text, rendered_text)

    assert result["is_js_shell"] is False
    assert result["ratio"] == 1.0


ROBOTS_TXT = """
User-agent: GPTBot
Disallow: /

User-agent: ClaudeBot
Allow: /

User-agent: *
Disallow: /private/
"""


def test_parse_robots_for_ai_crawlers():
    result = parse_robots_for_ai_crawlers(ROBOTS_TXT)

    assert result["GPTBot"] == "disallowed"
    assert result["ClaudeBot"] == "allowed"
    assert result["PerplexityBot"] == "unmentioned"
    assert result["Google-Extended"] == "unmentioned"
    assert result["CCBot"] == "unmentioned"
    assert result["OAI-SearchBot"] == "unmentioned"


VALID_SITEMAP = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://example.com/</loc></url>
  <url><loc>https://example.com/about</loc></url>
</urlset>"""

INVALID_SITEMAP = "<urlset><url><loc>https://example.com/</loc></urlset>"


def test_validate_sitemap_valid():
    result = validate_sitemap(VALID_SITEMAP)
    assert result["valid"] is True
    assert result["url_count"] == 2
    assert result["error"] is None


def test_validate_sitemap_invalid():
    result = validate_sitemap(INVALID_SITEMAP)
    assert result["valid"] is False
    assert result["url_count"] == 0
    assert result["error"] is not None
