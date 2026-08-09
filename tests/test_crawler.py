from src.crawler import _extract_same_domain_links

SAMPLE_HTML = """
<html><body>
<a href="/about">About</a>
<a href="https://example.com/pricing">Pricing</a>
<a href="https://external.com/page">External</a>
<a href="/docs/guide.pdf">PDF doc</a>
<a href="/style.css">Stylesheet</a>
<a href="#section">Anchor</a>
<a href="mailto:hi@example.com">Email</a>
<a href="/about#team">About with fragment</a>
</body></html>
"""


def test_extract_same_domain_links_filters_correctly():
    links = _extract_same_domain_links(SAMPLE_HTML, base_url="https://example.com/")

    assert "https://example.com/about" in links
    assert "https://example.com/pricing" in links
    assert not any("external.com" in link for link in links)
    assert not any(link.endswith(".pdf") for link in links)
    assert not any(link.endswith(".css") for link in links)
    assert not any("#" in link for link in links)
    assert not any(link.startswith("mailto:") for link in links)


from unittest.mock import patch

from src.crawler import crawl_site


def test_crawl_site_follows_links_up_to_max_pages():
    site_cfg = {"domain": "example.com", "extra_paths": [], "max_pages": 3}

    page_html = {
        "https://example.com/": '<a href="https://example.com/page1">1</a><a href="https://example.com/page2">2</a>',
        "https://example.com/page1": '<a href="https://example.com/page2">2</a><a href="https://example.com/page3">3</a>',
        "https://example.com/page2": "<p>no links</p>",
    }

    def fake_raw(url, timeout=15):
        return {"text": f"raw:{url}", "status": 200, "error": None}

    def fake_rendered(url, timeout_ms=15000):
        html = page_html.get(url, "<p>fallback</p>")
        return {"text": f"rendered:{url}", "html": html, "error": None}

    with patch("src.crawler.fetch_raw_html", side_effect=fake_raw), \
         patch("src.crawler.fetch_rendered_html", side_effect=fake_rendered), \
         patch("src.crawler.fetch_text_url", return_value=None):
        result = crawl_site(site_cfg)

    assert len(result["pages"]) == 3
    visited_urls = [p["path"] for p in result["pages"]]
    assert "https://example.com/" in visited_urls
    assert len(set(visited_urls)) == 3


def test_crawl_site_seeds_from_extra_paths():
    site_cfg = {"domain": "example.com", "extra_paths": ["/special"], "max_pages": 5}

    def fake_raw(url, timeout=15):
        return {"text": "raw", "status": 200, "error": None}

    def fake_rendered(url, timeout_ms=15000):
        return {"text": "rendered", "html": "<p>no links</p>", "error": None}

    with patch("src.crawler.fetch_raw_html", side_effect=fake_raw), \
         patch("src.crawler.fetch_rendered_html", side_effect=fake_rendered), \
         patch("src.crawler.fetch_text_url", return_value=None):
        result = crawl_site(site_cfg)

    visited_urls = [p["path"] for p in result["pages"]]
    assert "https://example.com/special" in visited_urls


def test_crawl_site_defaults_max_pages_when_omitted():
    site_cfg = {"domain": "example.com", "extra_paths": []}  # no max_pages key

    def fake_raw(url, timeout=15):
        return {"text": "raw", "status": 200, "error": None}

    def fake_rendered(url, timeout_ms=15000):
        return {"text": "rendered", "html": "<p>no links</p>", "error": None}

    with patch("src.crawler.fetch_raw_html", side_effect=fake_raw), \
         patch("src.crawler.fetch_rendered_html", side_effect=fake_rendered), \
         patch("src.crawler.fetch_text_url", return_value=None):
        result = crawl_site(site_cfg)

    assert len(result["pages"]) == 1


def test_crawl_site_does_not_double_crawl_homepage_via_trailing_slash():
    site_cfg = {"domain": "example.com", "extra_paths": [], "max_pages": 5}

    def fake_raw(url, timeout=15):
        return {"text": "raw", "status": 200, "error": None}

    def fake_rendered(url, timeout_ms=15000):
        # Homepage links to itself via a bare "/" href -- the classic logo/home-link case.
        return {"text": "rendered", "html": '<a href="/">Home</a><a href="/about">About</a>', "error": None}

    with patch("src.crawler.fetch_raw_html", side_effect=fake_raw), \
         patch("src.crawler.fetch_rendered_html", side_effect=fake_rendered), \
         patch("src.crawler.fetch_text_url", return_value=None):
        result = crawl_site(site_cfg)

    visited_urls = [p["path"] for p in result["pages"]]
    assert visited_urls.count("https://example.com/") == 1
    assert "https://example.com" not in visited_urls


def test_crawl_site_max_pages_floor_is_one():
    site_cfg = {"domain": "example.com", "extra_paths": [], "max_pages": 0}

    def fake_raw(url, timeout=15):
        return {"text": "raw", "status": 200, "error": None}

    def fake_rendered(url, timeout_ms=15000):
        return {"text": "rendered", "html": "<p>no links</p>", "error": None}

    with patch("src.crawler.fetch_raw_html", side_effect=fake_raw), \
         patch("src.crawler.fetch_rendered_html", side_effect=fake_rendered), \
         patch("src.crawler.fetch_text_url", return_value=None):
        result = crawl_site(site_cfg)

    assert len(result["pages"]) == 1
