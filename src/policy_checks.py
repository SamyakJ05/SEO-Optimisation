"""Brand/ecosystem-linkage compliance: scan rendered text for banned terms."""


def check_banned_terms(rendered_text: str, banned_terms: list[str], context_chars: int = 50) -> list[dict]:
    matches = []
    for term in banned_terms:
        start = 0
        while True:
            index = rendered_text.find(term, start)
            if index == -1:
                break
            ctx_start = max(0, index - context_chars)
            ctx_end = min(len(rendered_text), index + len(term) + context_chars)
            matches.append({
                "term": term,
                "index": index,
                "context": rendered_text[ctx_start:ctx_end],
            })
            start = index + len(term)
    return matches
