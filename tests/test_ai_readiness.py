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


def test_analyze_js_shell_flags_shell_page_from_unnormalized_raw_html():
    """Regression test for the run_audit.py pipeline bug where raw HTML (tags/scripts
    included) was compared directly against rendered plain text. Both sides must be
    passed through the same BeautifulSoup(...).get_text(...) extraction before
    comparison, or a real JS-shell SPA (whose raw HTML is padded with a large inline
    script bundle) will never trip the is_js_shell floor/ratio checks."""
    raw_html = (
        "<html><head><script>"
        + ("window.__INLINE_BUNDLE__ = 'x'; " * 200)
        + "</script></head><body><div id=\"root\"></div></body></html>"
    )
    rendered_html = (FIXTURES / "js_shell_rendered.html").read_text()

    raw_text = BeautifulSoup(raw_html, "lxml").get_text(separator=" ", strip=True)
    rendered_text = BeautifulSoup(rendered_html, "lxml").get_text(separator=" ", strip=True)

    result = analyze_js_shell(raw_text, rendered_text)

    assert result["is_js_shell"] is True

    # Demonstrate the bug this guards against: comparing raw HTML *source* (tags,
    # scripts, and all) against rendered text — as the old run_audit.py code did —
    # would have hidden the shell because the inline bundle inflates raw length past
    # the rendered text length, producing a ratio > 1 and failing to flag it.
    buggy_result = analyze_js_shell(raw_html, rendered_text)
    assert buggy_result["is_js_shell"] is False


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
    assert result["PerplexityBot"] == "allowed"
    assert result["Google-Extended"] == "allowed"
    assert result["CCBot"] == "allowed"
    assert result["OAI-SearchBot"] == "allowed"


GROUPED_ROBOTS_TXT = """
User-agent: GPTBot
User-agent: CCBot
Disallow: /
"""


def test_parse_robots_for_ai_crawlers_grouped_user_agents():
    """Regression test: consecutive User-agent lines sharing one rule block must all
    receive the directives that follow, not just the last-seen agent in the group."""
    result = parse_robots_for_ai_crawlers(GROUPED_ROBOTS_TXT)

    assert result["GPTBot"] == "disallowed"
    assert result["CCBot"] == "disallowed"


WILDCARD_BLOCKS_ALL_ROBOTS_TXT = """
User-agent: *
Disallow: /
"""


def test_parse_robots_for_ai_crawlers_falls_back_to_wildcard_disallow():
    result = parse_robots_for_ai_crawlers(WILDCARD_BLOCKS_ALL_ROBOTS_TXT)

    for ua in ["GPTBot", "ClaudeBot", "PerplexityBot", "Google-Extended", "CCBot", "OAI-SearchBot"]:
        assert result[ua] == "disallowed"


def test_parse_robots_for_ai_crawlers_truly_unmentioned_with_no_wildcard():
    robots_txt = "User-agent: SomeOtherBot\nDisallow: /\n"

    result = parse_robots_for_ai_crawlers(robots_txt)

    for ua in ["GPTBot", "ClaudeBot", "PerplexityBot", "Google-Extended", "CCBot", "OAI-SearchBot"]:
        assert result[ua] == "unmentioned"


def test_parse_robots_for_ai_crawlers_bare_disallow_means_allow_all():
    robots_txt = "User-agent: *\nDisallow:\n"

    result = parse_robots_for_ai_crawlers(robots_txt)

    for ua in ["GPTBot", "ClaudeBot", "PerplexityBot", "Google-Extended", "CCBot", "OAI-SearchBot"]:
        assert result[ua] == "allowed"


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
    assert result["is_index"] is False


SITEMAPINDEX_XML = """<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <sitemap><loc>https://example.com/sitemap1.xml</loc></sitemap>
  <sitemap><loc>https://example.com/sitemap2.xml</loc></sitemap>
</sitemapindex>"""


def test_validate_sitemap_detects_sitemapindex():
    result = validate_sitemap(SITEMAPINDEX_XML)

    assert result["valid"] is True
    assert result["is_index"] is True
    assert result["url_count"] == 2


def test_validate_sitemap_urlset_is_not_index():
    result = validate_sitemap(VALID_SITEMAP)

    assert result["is_index"] is False
