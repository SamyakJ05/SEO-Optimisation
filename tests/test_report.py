from src.report import score_ai_readiness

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
