from src.schema_checks import check_schema_entities, extract_schema_entities, score_schema


def test_extract_schema_entities_empty_when_no_json_ld():
    assert extract_schema_entities([]) == []


def test_extract_schema_entities_flat_object():
    json_ld = [{"raw": "...", "error": None, "parsed": {"@type": "Organization", "name": "Acme", "url": "https://acme.com"}}]
    entities = extract_schema_entities(json_ld)
    assert entities == [{"type": "Organization", "properties": {"name": "Acme", "url": "https://acme.com"}}]


def test_extract_schema_entities_flattens_graph():
    json_ld = [{"raw": "...", "error": None, "parsed": {
        "@graph": [
            {"@type": "Organization", "name": "Acme"},
            {"@type": "WebSite", "name": "Acme Site", "url": "https://acme.com"},
        ]
    }}]
    entities = extract_schema_entities(json_ld)
    assert len(entities) == 2
    assert {e["type"] for e in entities} == {"Organization", "WebSite"}


def test_extract_schema_entities_flattens_multi_root_array():
    json_ld = [{"raw": "...", "error": None, "parsed": [
        {"@type": "Organization", "name": "Acme"},
        {"@type": "BreadcrumbList", "itemListElement": []},
    ]}]
    entities = extract_schema_entities(json_ld)
    assert len(entities) == 2


def test_extract_schema_entities_skips_blocks_with_parse_error():
    json_ld = [{"raw": "not json", "error": "Expecting value", "parsed": None}]
    assert extract_schema_entities(json_ld) == []


def test_check_schema_entities_complete_organization_has_no_missing():
    entities = [{"type": "Organization", "properties": {"name": "Acme", "url": "https://acme.com", "logo": "x", "sameAs": [], "contactPoint": {}}}]
    result = check_schema_entities(entities)
    assert result == [{"type": "Organization", "recognized": True, "missing_required": [], "missing_recommended": []}]


def test_check_schema_entities_reports_missing_required_and_recommended():
    entities = [{"type": "Product", "properties": {"name": "Widget"}}]
    result = check_schema_entities(entities)
    assert result[0]["recognized"] is True
    assert result[0]["missing_required"] == []
    assert set(result[0]["missing_recommended"]) == {"image", "description", "offers", "aggregateRating", "review"}


def test_check_schema_entities_missing_required_property():
    entities = [{"type": "Article", "properties": {"headline": "Title only"}}]
    result = check_schema_entities(entities)
    assert result[0]["missing_required"] == ["datePublished"]


def test_check_schema_entities_unrecognized_type():
    entities = [{"type": "SomeUnknownType", "properties": {}}]
    result = check_schema_entities(entities)
    assert result == [{"type": "SomeUnknownType", "recognized": False, "missing_required": [], "missing_recommended": []}]


def test_check_schema_entities_matches_type_from_list():
    entities = [{"type": ["Thing", "Product"], "properties": {"name": "Widget", "offers": {}}}]
    result = check_schema_entities(entities)
    assert result[0]["recognized"] is True
    assert result[0]["type"] == ["Thing", "Product"]


def test_check_schema_entities_local_business_alias_uses_same_requirements_as_local_business():
    entities = [{"type": "Restaurant", "properties": {"name": "Cafe"}}]
    result = check_schema_entities(entities)
    assert result[0]["recognized"] is True
    assert result[0]["missing_required"] == ["address"]


def test_score_schema_no_json_ld_returns_sixty():
    assert score_schema([]) == 60.0


def test_score_schema_complete_organization_scores_full():
    json_ld = [{"raw": "...", "error": None, "parsed": {"@type": "Organization", "name": "Acme", "url": "https://acme.com", "logo": "x", "sameAs": [], "contactPoint": {}}}]
    assert score_schema(json_ld) == 100.0


def test_score_schema_deducts_for_parse_error():
    json_ld = [{"raw": "bad", "error": "Expecting value", "parsed": None}]
    assert score_schema(json_ld) == 85.0


def test_score_schema_deducts_for_unrecognized_type():
    json_ld = [{"raw": "...", "error": None, "parsed": {"@type": "SomeUnknownType", "foo": "bar"}}]
    assert score_schema(json_ld) == 90.0


def test_score_schema_deducts_for_missing_required_and_recommended():
    json_ld = [{"raw": "...", "error": None, "parsed": {"@type": "Article", "headline": "Title"}}]
    # missing required: datePublished (-15); missing recommended: author, image, dateModified (-5 each = -15)
    assert score_schema(json_ld) == 70.0


def test_score_schema_floors_at_zero():
    json_ld = [{"raw": "...", "error": None, "parsed": {"@type": "Product", "name": "x"}} for _ in range(10)]
    assert score_schema(json_ld) == 0.0


def test_check_schema_entities_handles_non_string_type_without_crashing():
    entities = [{"type": {"foo": "bar"}, "properties": {}}]
    result = check_schema_entities(entities)
    assert result == [{"type": {"foo": "bar"}, "recognized": False, "missing_required": [], "missing_recommended": []}]


def test_check_schema_entities_handles_list_type_with_non_string_element():
    entities = [{"type": [{"foo": "bar"}, "Product"], "properties": {"name": "Widget"}}]
    result = check_schema_entities(entities)
    assert result[0]["recognized"] is True
    assert result[0]["missing_required"] == []


def test_check_schema_entities_empty_type_list_is_unrecognized():
    entities = [{"type": [], "properties": {}}]
    result = check_schema_entities(entities)
    assert result == [{"type": [], "recognized": False, "missing_required": [], "missing_recommended": []}]


def test_score_schema_handles_non_string_type_without_crashing():
    json_ld = [{"raw": "...", "error": None, "parsed": {"@type": {"foo": "bar"}, "name": "x"}}]
    # Unrecognized-type deduction (-10) applies; the key point is this does not raise.
    assert score_schema(json_ld) == 90.0


def test_score_schema_handles_one_valid_entity_and_one_parse_error_on_same_page():
    json_ld = [
        {"raw": "...", "error": None, "parsed": {"@type": "Organization", "name": "Acme", "url": "https://acme.com", "logo": "x", "sameAs": [], "contactPoint": {}}},
        {"raw": "bad", "error": "Expecting value", "parsed": None},
    ]
    # Complete Organization (0 deduction) + one parse-error block (-15).
    assert score_schema(json_ld) == 85.0
