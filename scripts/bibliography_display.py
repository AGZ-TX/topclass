import re


def display_identity(material, identity):
    result = dict(identity)
    title = material.get("resource_title") or material.get("title")
    if isinstance(title, str) and title.strip():
        result["title"] = title.strip()
    authors = result.get("authors", "")
    if "$$Q" in authors:
        authors = re.sub(r"\s*\[(?:author|editor)\]\s*", " ", authors.split("$$Q", 1)[0], flags=re.I).strip()
    citation = material.get("citation", "")
    if isinstance(citation, str):
        marker = re.match(r"^\[([A-Za-z0-9&]{1,12})\]\s*=\s*", citation)
        if marker:
            authors = re.sub(r"^" + re.escape(marker[1]) + r"\]\s*=\s*", "", authors)
    result["authors"] = authors
    if str(result.get("edition", "")).strip().casefold() in {"na", "n/a", "unknown", "not stated", "not_stated"}:
        result["edition"] = ""
    return result
