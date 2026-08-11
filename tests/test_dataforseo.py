from unittest.mock import MagicMock, patch

import pytest

from src.dataforseo import (
    estimate_flow_b_cost,
    fetch_backlinks_summary,
    fetch_keyword_gap,
    fetch_keyword_ideas,
    fetch_rank_tracking,
)


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr("src.dataforseo.time.sleep", lambda *_: None)


def _mock_response(json_data, status_code=200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data
    resp.text = str(json_data)
    return resp


def test_fetch_keyword_ideas_empty_seed_returns_empty_list():
    assert fetch_keyword_ideas([], "user", "pass") == []


def test_fetch_keyword_ideas_parses_search_volume_and_competition():
    ideas_response = _mock_response({"tasks": [{"result": [{"items": [
        {"keyword": "widget repair", "keyword_info": {"search_volume": 320, "competition_level": "LOW"}},
        {"keyword": "widget cleaning", "keyword_info": {"search_volume": 90, "competition_level": "MEDIUM"}},
    ]}]}]})
    with patch("src.dataforseo.requests.post", return_value=ideas_response) as mock_post:
        result = fetch_keyword_ideas(["widgets"], "user", "pass")

    assert result == [
        {"keyword": "widget repair", "search_volume": 320, "competition_level": "LOW"},
        {"keyword": "widget cleaning", "search_volume": 90, "competition_level": "MEDIUM"},
    ]
    assert mock_post.call_args.kwargs["auth"] == ("user", "pass")


def test_fetch_keyword_ideas_missing_keyword_info_yields_none_fields():
    ideas_response = _mock_response({"tasks": [{"result": [{"items": [
        {"keyword": "widget repair"},
    ]}]}]})
    with patch("src.dataforseo.requests.post", return_value=ideas_response):
        result = fetch_keyword_ideas(["widgets"], "user", "pass")

    assert result == [{"keyword": "widget repair", "search_volume": None, "competition_level": None}]


def test_fetch_keyword_ideas_all_calls_fail_returns_none():
    with patch("src.dataforseo.requests.post", return_value=_mock_response({}, status_code=500)):
        result = fetch_keyword_ideas(["widgets"], "user", "pass")

    assert result is None


def test_fetch_keyword_ideas_drops_items_with_no_keyword():
    ideas_response = _mock_response({"tasks": [{"result": [{"items": [
        {"keyword_info": {"search_volume": 50, "competition_level": "LOW"}},
        {"keyword": "widget repair", "keyword_info": {"search_volume": 320, "competition_level": "LOW"}},
    ]}]}]})
    with patch("src.dataforseo.requests.post", return_value=ideas_response):
        result = fetch_keyword_ideas(["widgets"], "user", "pass")

    assert result == [{"keyword": "widget repair", "search_volume": 320, "competition_level": "LOW"}]


def test_fetch_rank_tracking_empty_keywords_returns_empty_list():
    assert fetch_rank_tracking("example.com", [], "user", "pass") == []


def test_fetch_rank_tracking_finds_domain_position():
    serp_response = {"tasks": [{"result": [{"items": [
        {"type": "organic", "domain": "other.com", "rank_absolute": 1},
        {"type": "organic", "domain": "example.com", "rank_absolute": 4},
    ]}]}]}
    with patch("src.dataforseo.requests.post", return_value=_mock_response(serp_response)) as mock_post:
        result = fetch_rank_tracking("example.com", ["widgets"], "user", "pass")

    assert result == [{"keyword": "widgets", "position": 4}]
    assert mock_post.call_args.kwargs["auth"] == ("user", "pass")


def test_fetch_rank_tracking_not_found_gives_none_position():
    serp_response = {"tasks": [{"result": [{"items": [
        {"type": "organic", "domain": "other.com", "rank_absolute": 1},
    ]}]}]}
    with patch("src.dataforseo.requests.post", return_value=_mock_response(serp_response)):
        result = fetch_rank_tracking("example.com", ["widgets"], "user", "pass")

    assert result == [{"keyword": "widgets", "position": None}]


def test_fetch_rank_tracking_all_calls_fail_returns_none():
    with patch("src.dataforseo.requests.post", return_value=_mock_response({}, status_code=500)):
        result = fetch_rank_tracking("example.com", ["widgets", "gadgets"], "user", "pass")

    assert result is None


def test_fetch_rank_tracking_partial_failure_keeps_succeeded_entries():
    ok_response = _mock_response({"tasks": [{"result": [{"items": [
        {"type": "organic", "domain": "example.com", "rank_absolute": 2},
    ]}]}]})
    fail_response = _mock_response({}, status_code=500)

    with patch("src.dataforseo.requests.post", side_effect=[ok_response, fail_response, fail_response, fail_response]):
        result = fetch_rank_tracking("example.com", ["widgets", "gadgets"], "user", "pass")

    assert result == [
        {"keyword": "widgets", "position": 2},
        {"keyword": "gadgets", "position": None},
    ]


def test_fetch_rank_tracking_retries_on_5xx_then_succeeds():
    ok_response = _mock_response({"tasks": [{"result": [{"items": [
        {"type": "organic", "domain": "example.com", "rank_absolute": 1},
    ]}]}]})
    fail_response = _mock_response({}, status_code=503)

    with patch("src.dataforseo.requests.post", side_effect=[fail_response, ok_response]) as mock_post:
        result = fetch_rank_tracking("example.com", ["widgets"], "user", "pass")

    assert result == [{"keyword": "widgets", "position": 1}]
    assert mock_post.call_count == 2


def test_fetch_keyword_gap_empty_competitors_returns_empty_list():
    assert fetch_keyword_gap("example.com", [], "user", "pass") == []


def test_fetch_keyword_gap_returns_keywords_competitor_ranks_for_but_domain_does_not():
    gap_response = _mock_response({"tasks": [{"result": [{"items": [
        {"keyword": "widgets", "first_domain_serp_element": {"rank_group": 3}, "second_domain_serp_element": None},
        {"keyword": "gadgets", "first_domain_serp_element": {"rank_group": 5}, "second_domain_serp_element": {"rank_group": 2}},
    ]}]}]})
    with patch("src.dataforseo.requests.post", return_value=gap_response):
        result = fetch_keyword_gap("example.com", ["competitor.com"], "user", "pass")

    assert result == [{"competitor_domain": "competitor.com", "keyword": "widgets", "competitor_position": 3}]


def test_fetch_keyword_gap_all_calls_fail_returns_none():
    with patch("src.dataforseo.requests.post", return_value=_mock_response({}, status_code=500)):
        result = fetch_keyword_gap("example.com", ["competitor.com"], "user", "pass")

    assert result is None


def test_fetch_backlinks_summary_success():
    summary_response = _mock_response({"tasks": [{"result": [
        {"referring_domains": 120, "backlinks": 4300},
    ]}]})
    with patch("src.dataforseo.requests.post", return_value=summary_response):
        result = fetch_backlinks_summary("example.com", "user", "pass")

    assert result == {"referring_domains": 120, "total_backlinks": 4300}


def test_fetch_backlinks_summary_failure_returns_none():
    with patch("src.dataforseo.requests.post", return_value=_mock_response({}, status_code=500)):
        result = fetch_backlinks_summary("example.com", "user", "pass")

    assert result is None


def test_estimate_flow_b_cost_combines_keyword_and_competitor_counts():
    cost = estimate_flow_b_cost(["a", "b", "c"], ["comp1"])
    assert cost == pytest.approx(3 * 0.006 + 1 * 0.02 + 0.02 + 0.05)


def test_estimate_flow_b_cost_omits_keyword_ideas_cost_when_no_target_keywords():
    cost = estimate_flow_b_cost([], ["comp1"])
    assert cost == pytest.approx(1 * 0.02 + 0.02)


def test_fetch_rank_tracking_does_not_false_positive_on_substring_domain():
    serp_response = _mock_response({"tasks": [{"result": [{"items": [
        {"type": "organic", "domain": "notexample.com", "rank_absolute": 1},
        {"type": "organic", "domain": "example.com", "rank_absolute": 9},
    ]}]}]})
    with patch("src.dataforseo.requests.post", return_value=serp_response):
        result = fetch_rank_tracking("example.com", ["widgets"], "user", "pass")

    assert result == [{"keyword": "widgets", "position": 9}]


def test_fetch_rank_tracking_matches_subdomain_of_tracked_domain():
    serp_response = _mock_response({"tasks": [{"result": [{"items": [
        {"type": "organic", "domain": "shop.example.com", "rank_absolute": 3},
    ]}]}]})
    with patch("src.dataforseo.requests.post", return_value=serp_response):
        result = fetch_rank_tracking("example.com", ["widgets"], "user", "pass")

    assert result == [{"keyword": "widgets", "position": 3}]


def test_estimate_flow_b_cost_zero_keywords_and_competitors_is_just_backlinks_cost():
    assert estimate_flow_b_cost([], []) == pytest.approx(0.02)
