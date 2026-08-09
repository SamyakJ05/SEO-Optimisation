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
