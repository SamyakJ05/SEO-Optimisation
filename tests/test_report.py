from src.report import build_site_report, score_ai_readiness, score_overall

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


def test_build_site_report_broken_link_only_penalizes_pages_that_link_to_it():
    site_cfg = {"domain": "example.com", "display_name": "Example", "banned_terms": []}
    page_with_broken_link = {**FULL_SEO_DATA, "internal_links": ["https://example.com/dead"]}
    page_without_it = {**FULL_SEO_DATA, "internal_links": ["https://example.com/fine"]}
    broken_links = [{"url": "https://example.com/dead", "status": 404, "broken": True, "error": None}]

    report = build_site_report(
        site_cfg, {}, [page_with_broken_link, page_without_it], [NORMAL_JS_SHELL, NORMAL_JS_SHELL],
        CLEAN_ROBOTS, {"valid": True, "url_count": 1, "error": None, "is_index": False},
        broken_links, [], None,
    )

    assert report["scores"]["seo"] == 99.5  # (99 for the linking page + 100 for the other) / 2


def test_build_site_report_dedupes_repeated_broken_link_on_same_page():
    site_cfg = {"domain": "example.com", "display_name": "Example", "banned_terms": []}
    page = {**FULL_SEO_DATA, "internal_links": [
        "https://example.com/dead", "https://example.com/dead", "https://example.com/dead",
    ]}
    broken_links = [{"url": "https://example.com/dead", "status": 404, "broken": True, "error": None}]

    report = build_site_report(
        site_cfg, {}, [page], [NORMAL_JS_SHELL],
        CLEAN_ROBOTS, {"valid": True, "url_count": 1, "error": None, "is_index": False},
        broken_links, [], None,
    )

    # Same broken URL linked 3x on one page must still cost exactly 1 point, not 3.
    assert report["scores"]["seo"] == 99.0


def test_build_site_report_dedupes_policy_matches_by_term_for_scoring():
    site_cfg = {"domain": "example.com", "display_name": "Example", "banned_terms": ["BadBrand"]}
    policy_matches = [
        {"term": "BadBrand", "index": 5, "context": "...one...", "page": "https://example.com/"},
        {"term": "BadBrand", "index": 50, "context": "...two...", "page": "https://example.com/about"},
    ]

    report = build_site_report(
        site_cfg, {}, [FULL_SEO_DATA], [NORMAL_JS_SHELL],
        CLEAN_ROBOTS, {"valid": True, "url_count": 1, "error": None, "is_index": False},
        [], policy_matches, None,
    )

    # Same term found on 2 different pages must cost 20 points once, not 40 --
    # otherwise policy score becomes dependent on how many pages got crawled.
    assert report["scores"]["policy"] == 80.0
    # Both occurrences are still preserved in the report for display purposes.
    assert len(report["policy_matches"]) == 2


def test_build_site_report_includes_schema_score_and_result():
    site_cfg = {"domain": "example.com", "display_name": "Example", "banned_terms": []}
    page_with_org = {
        **FULL_SEO_DATA,
        "json_ld": [{"raw": "...", "error": None, "parsed": {"@type": "Organization", "name": "Example", "url": "https://example.com"}}],
    }

    report = build_site_report(
        site_cfg, {}, [page_with_org], [NORMAL_JS_SHELL],
        CLEAN_ROBOTS, {"valid": True, "url_count": 1, "error": None, "is_index": False},
        [], [], None,
    )

    assert report["scores"]["schema"] == 85.0  # Organization: required met, missing 3 recommended (-5 each)
    assert report["schema_result"]["entities"] == [{
        "type": "Organization", "recognized": True,
        "missing_required": [], "missing_recommended": ["logo", "sameAs", "contactPoint"],
    }]


def test_build_site_report_schema_defaults_to_sixty_when_no_json_ld():
    site_cfg = {"domain": "example.com", "display_name": "Example", "banned_terms": []}

    report = build_site_report(
        site_cfg, {}, [FULL_SEO_DATA], [NORMAL_JS_SHELL],
        CLEAN_ROBOTS, {"valid": True, "url_count": 1, "error": None, "is_index": False},
        [], [], None,
    )

    assert report["scores"]["schema"] == 60.0
    assert report["schema_result"]["entities"] == []


def test_build_site_report_aggregates_schema_entities_across_pages():
    site_cfg = {"domain": "example.com", "display_name": "Example", "banned_terms": []}
    page_a = {**FULL_SEO_DATA, "json_ld": [{"raw": "...", "error": None, "parsed": {"@type": "BreadcrumbList", "itemListElement": []}}]}
    page_b = {**FULL_SEO_DATA, "json_ld": [{"raw": "...", "error": None, "parsed": {"@type": "FAQPage", "mainEntity": []}}]}

    report = build_site_report(
        site_cfg, {}, [page_a, page_b], [NORMAL_JS_SHELL, NORMAL_JS_SHELL],
        CLEAN_ROBOTS, {"valid": True, "url_count": 1, "error": None, "is_index": False},
        [], [], None,
    )

    types_found = {e["type"] for e in report["schema_result"]["entities"]}
    assert types_found == {"BreadcrumbList", "FAQPage"}
    assert report["scores"]["schema"] == 100.0  # both pages' single entity fully satisfies its type


def test_score_overall_weighted_average_with_all_scores_present():
    scores = {"performance": 80.0, "seo": 90.0, "ai_readiness": 70.0, "ui_ux": 60.0, "policy": 100.0, "schema": 50.0}
    # 0.25*90 + 0.20*80 + 0.15*100 + 0.15*70 + 0.15*60 + 0.10*50 = 78.0
    assert score_overall(scores) == 78.0


def test_score_overall_renormalizes_when_performance_missing():
    scores = {"performance": None, "seo": 90.0, "ai_readiness": 70.0, "ui_ux": 60.0, "policy": 100.0, "schema": 50.0}
    # total_weight = .25+.15+.15+.15+.10 = 0.80
    # weighted_sum = .25*90 + .15*100 + .15*70 + .15*60 + .10*50 = 62.0
    # 62.0 / 0.80 = 77.5
    assert score_overall(scores) == 77.5


def test_score_overall_returns_none_when_all_scores_missing():
    scores = {"performance": None, "seo": None, "ai_readiness": None, "ui_ux": None, "policy": None, "schema": None}
    assert score_overall(scores) is None


def test_score_overall_ignores_unrelated_keys():
    scores = {"performance": 100.0, "seo": 100.0, "ai_readiness": 100.0, "ui_ux": 100.0, "policy": 100.0, "schema": 100.0, "overall": 999.0}
    assert score_overall(scores) == 100.0


def test_score_overall_includes_zero_scores_rather_than_treating_them_as_missing():
    scores = {"performance": None, "seo": 0.0, "ai_readiness": 100.0, "ui_ux": 100.0, "policy": 100.0, "schema": 100.0}
    # total_weight (performance excluded) = .25+.15+.15+.15+.10 = 0.80
    # weighted_sum = .25*0 + .15*100 + .15*100 + .15*100 + .10*100 = 55.0
    # 55.0 / 0.80 = 68.75 -> rounds to 68.8
    assert score_overall(scores) == 68.8


def test_build_site_report_includes_overall_score():
    site_cfg = {"domain": "example.com", "display_name": "Example", "banned_terms": []}

    report = build_site_report(
        site_cfg, {}, [FULL_SEO_DATA], [NORMAL_JS_SHELL],
        CLEAN_ROBOTS, {"valid": True, "url_count": 1, "error": None, "is_index": False},
        [], [], None,
    )

    # FULL_SEO_DATA + CLEAN_ROBOTS + this sitemap + no banned_terms + no json_ld + no perf_result
    # produces seo=100, ui_ux=100, ai_readiness=100, policy=100, schema=60, performance=None.
    # total_weight (performance excluded) = .25+.15+.15+.15+.10 = 0.80
    # weighted_sum = .25*100 + .15*100 + .15*100 + .15*100 + .10*60 = 76.0
    # 76.0 / 0.80 = 95.0
    assert report["scores"]["overall"] == 95.0
