"""AI-crawler readability checks: JS-shell detection, robots.txt parsing, sitemap validation."""

import xml.etree.ElementTree as ET


def analyze_js_shell(raw_text: str, rendered_text: str, min_ratio: float = 0.10, min_floor: int = 200) -> dict:
    raw_length = len(raw_text)
    rendered_length = len(rendered_text)
    ratio = (raw_length / rendered_length) if rendered_length else 1.0
    is_js_shell = raw_length < min_floor or ratio < min_ratio
    return {
        "raw_length": raw_length,
        "rendered_length": rendered_length,
        "ratio": ratio,
        "is_js_shell": is_js_shell,
    }


AI_CRAWLER_USER_AGENTS = [
    "GPTBot",
    "ClaudeBot",
    "PerplexityBot",
    "Google-Extended",
    "CCBot",
    "OAI-SearchBot",
]


def _parse_robots_blocks(robots_txt: str) -> dict:
    """Return {user_agent_lower: [(directive, path), ...]} from raw robots.txt text."""
    blocks: dict[str, list] = {}
    current_agents: list[str] = []
    prev_was_user_agent = False
    for line in robots_txt.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        field, _, value = line.partition(":")
        field = field.strip().lower()
        value = value.strip()
        if field == "user-agent":
            agent = value.lower()
            if not prev_was_user_agent:
                current_agents = []
            current_agents.append(agent)
            blocks.setdefault(agent, [])
            prev_was_user_agent = True
        elif field in ("disallow", "allow") and current_agents:
            for agent in current_agents:
                blocks[agent].append((field, value))
            prev_was_user_agent = False
        else:
            prev_was_user_agent = False
    return blocks


def parse_robots_for_ai_crawlers(robots_txt: str) -> dict:
    blocks = _parse_robots_blocks(robots_txt)
    result = {}
    for ua in AI_CRAWLER_USER_AGENTS:
        key = ua.lower()
        directives = blocks.get(key)
        if directives is None:
            directives = blocks.get("*")
            if directives is None:
                result[ua] = "unmentioned"
                continue
        # A bare "Disallow:" with an empty value means "nothing is disallowed"
        # (RFC 9309) -- i.e. allowed. Only "Disallow: /" blocks everything.
        blocks_everything = any(d == "disallow" and path == "/" for d, path in directives)
        result[ua] = "disallowed" if blocks_everything else "allowed"
    return result


def validate_sitemap(sitemap_xml: str) -> dict:
    try:
        root = ET.fromstring(sitemap_xml)
    except ET.ParseError as exc:
        return {"valid": False, "url_count": 0, "error": str(exc), "is_index": False}

    root_tag = root.tag.rsplit("}", 1)[-1]
    is_index = root_tag == "sitemapindex"
    url_count = sum(1 for el in root.iter() if el.tag.endswith("}loc") or el.tag == "loc")
    return {"valid": True, "url_count": url_count, "error": None, "is_index": is_index}
