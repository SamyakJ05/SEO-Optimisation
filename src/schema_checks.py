"""Schema.org / JSON-LD structured-data extraction, validation, and scoring.
Scoped to a curated set of common types (not full schema.org coverage) --
framed as structured-data completeness against schema.org's own core
properties, not a claim of Google rich-result eligibility (which is
Google's call and changes over time)."""

SCHEMA_REQUIREMENTS = {
    "Organization": {"required": ["name", "url"], "recommended": ["logo", "sameAs", "contactPoint"]},
    "WebSite": {"required": ["name", "url"], "recommended": ["potentialAction"]},
    "WebPage": {"required": ["name"], "recommended": ["description", "url"]},
    "BreadcrumbList": {"required": ["itemListElement"], "recommended": []},
    "Article": {"required": ["headline", "datePublished"], "recommended": ["author", "image", "dateModified"]},
    "BlogPosting": {"required": ["headline", "datePublished"], "recommended": ["author", "image", "dateModified"]},
    "NewsArticle": {"required": ["headline", "datePublished"], "recommended": ["author", "image", "dateModified"]},
    "Product": {"required": ["name"], "recommended": ["image", "description", "offers", "aggregateRating", "review"]},
    "FAQPage": {"required": ["mainEntity"], "recommended": []},
    "LocalBusiness": {"required": ["name", "address"], "recommended": ["telephone", "openingHours", "geo"]},
}

# Common LocalBusiness subtypes, mapped to the same requirement set as LocalBusiness
# rather than pattern-matching on the type string (explicit, predictable, testable).
for _alias in ("Restaurant", "Store", "ProfessionalService"):
    SCHEMA_REQUIREMENTS[_alias] = SCHEMA_REQUIREMENTS["LocalBusiness"]


def _flatten_entity(node, out: list[dict]) -> None:
    if not isinstance(node, dict):
        return
    graph = node.get("@graph")
    if isinstance(graph, list):
        for item in graph:
            _flatten_entity(item, out)
        return
    out.append({"type": node.get("@type"), "properties": {k: v for k, v in node.items() if not k.startswith("@")}})


def extract_schema_entities(json_ld: list[dict]) -> list[dict]:
    """Flattens @graph-wrapped and multi-root JSON-LD blocks (both common in
    real-world CMS output) into one flat list of {"type", "properties"} entities.
    Blocks that failed to parse are skipped -- their parse failure is scored
    separately by score_schema."""
    entities = []
    for block in json_ld:
        if block.get("error") or block.get("parsed") is None:
            continue
        parsed = block["parsed"]
        if isinstance(parsed, list):
            for item in parsed:
                _flatten_entity(item, entities)
        else:
            _flatten_entity(parsed, entities)
    return entities


def check_schema_entities(entities: list[dict]) -> list[dict]:
    """For each entity, returns {"type", "recognized", "missing_required",
    "missing_recommended"} -- used both for scoring and for the report's
    display list of what structured data was found and what's incomplete."""
    results = []
    for entity in entities:
        entity_type = entity["type"]
        recognized_name = None
        if isinstance(entity_type, list):
            recognized_name = next((t for t in entity_type if isinstance(t, str) and t in SCHEMA_REQUIREMENTS), None)
        elif isinstance(entity_type, str) and entity_type in SCHEMA_REQUIREMENTS:
            recognized_name = entity_type

        if recognized_name is None:
            results.append({
                "type": entity_type,
                "recognized": False,
                "missing_required": [],
                "missing_recommended": [],
            })
            continue

        requirements = SCHEMA_REQUIREMENTS[recognized_name]
        properties = entity["properties"]
        missing_required = [p for p in requirements["required"] if p not in properties]
        missing_recommended = [p for p in requirements["recommended"] if p not in properties]
        results.append({
            "type": entity_type,
            "recognized": True,
            "missing_required": missing_required,
            "missing_recommended": missing_recommended,
        })
    return results


def score_schema(json_ld: list[dict]) -> float:
    if not json_ld:
        return 60.0

    entities = extract_schema_entities(json_ld)

    score = 100.0
    for block in json_ld:
        if block.get("error"):
            score -= 15

    for finding in check_schema_entities(entities):
        if not finding["recognized"]:
            score -= 10
            continue
        score -= len(finding["missing_required"]) * 15
        score -= len(finding["missing_recommended"]) * 5

    return max(0.0, round(score, 1))
