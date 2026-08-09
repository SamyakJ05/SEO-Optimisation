from src.report import score_ai_readiness, build_site_report

CLEAN_ROBOTS = {
    "GPTBot": "unmentioned",
    "ClaudeBot": "unmentioned",
    "PerplexityBot": "unmentioned",
    "Google-Extended": "unmentioned",
    "CCBot": "unmentioned",
    "OAI-SearchBot": "unmentioned",
}


def test_score_ai_readiness_no_penalty_for_sitemapindex_with_zero_direct_urls():
    js_shell = {"is_js_shell": False}
    sitemap = {"valid": True, "url_count": 0, "error": None, "is_index": True}

    score = score_ai_readiness(js_shell, CLEAN_ROBOTS, sitemap)

    assert score == 100.0


def test_score_ai_readiness_still_penalizes_genuinely_empty_urlset():
    js_shell = {"is_js_shell": False}
    sitemap = {"valid": True, "url_count": 0, "error": None, "is_index": False}

    score = score_ai_readiness(js_shell, CLEAN_ROBOTS, sitemap)

    assert score == 90.0


FULL_SEO_DATA = {
    "title": "A", "meta_description": "d", "canonical": "https://example.com/",
    "headings": {"h1": ["H"], "h2": [], "h3": [], "h4": [], "h5": [], "h6": []},
    "og_tags": {"og:title": "x", "og:description": "y", "og:image": "z"},
    "twitter_tags": {"twitter:card": "summary"},
    "json_ld": [], "internal_links": [], "external_links": [],
    "images_missing_alt": 0, "has_viewport_meta": True, "word_count": 500,
}

NORMAL_JS_SHELL = {"is_js_shell": False, "ratio": 1.0, "raw_length": 500, "rendered_length": 500}


def test_build_site_report_averages_scores_across_multiple_pages():
    site_cfg = {"domain": "example.com", "display_name": "Example", "banned_terms": []}
    page_a = dict(FULL_SEO_DATA)
    page_b = {
        **FULL_SEO_DATA,
        "title": None,
        "headings": {"h1": [], "h2": [], "h3": [], "h4": [], "h5": [], "h6": []},
    }

    report = build_site_report(
        site_cfg, {}, [page_a, page_b], [NORMAL_JS_SHELL, NORMAL_JS_SHELL],
        CLEAN_ROBOTS, {"valid": True, "url_count": 1, "error": None, "is_index": False},
        [], [], None,
    )

    assert report["scores"]["seo"] == 90.0  # (100 + 80) / 2 -- page_b loses 10 for missing title, 10 for missing h1
    assert report["scores"]["ui_ux"] == 85.0  # (100 + 70) / 2 -- page_b loses 30 for zero H1s
    assert report["scores"]["ai_readiness"] == 100.0
    assert report["pages_crawled"] == 2
    assert report["seo_data"] == page_a


def test_build_site_report_is_js_shell_true_if_any_page_is_shell():
    site_cfg = {"domain": "example.com", "display_name": "Example", "banned_terms": []}
    shell_js = {"is_js_shell": True, "ratio": 0.05, "raw_length": 20, "rendered_length": 400}

    report = build_site_report(
        site_cfg, {}, [FULL_SEO_DATA, FULL_SEO_DATA], [NORMAL_JS_SHELL, shell_js],
        CLEAN_ROBOTS, {"valid": True, "url_count": 1, "error": None, "is_index": False},
        [], [], None,
    )

    assert report["ai_result"]["js_shell"]["is_js_shell"] is True
    assert report["ai_result"]["js_shell"]["ratio"] == round((1.0 + 0.05) / 2, 3)
