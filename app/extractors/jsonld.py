"""Extraction of LinkedIn's embedded JSON-LD.

Public profile pages carry a <script type="application/ld+json"> block holding
an @graph. The Person node in that graph is the primary data source; the rest of
the graph is articles and posts, which we ignore.
"""
from __future__ import annotations

import json
import re
from typing import Any

_LD_BLOCK = re.compile(
    r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.S | re.I,
)


def extract_graph(html: str) -> list[dict[str, Any]]:
    """Return every node across all JSON-LD blocks on the page.

    A malformed block is skipped rather than fatal: one bad script tag should
    not cost us the whole profile.
    """
    nodes: list[dict[str, Any]] = []
    for match in _LD_BLOCK.finditer(html or ""):
        try:
            payload = json.loads(match.group(1).strip())
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(payload, dict) and "@graph" in payload:
            candidates = payload["@graph"]
        elif isinstance(payload, list):
            candidates = payload
        else:
            candidates = [payload]
        nodes.extend(n for n in candidates if isinstance(n, dict))
    return nodes


def find_person(nodes: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Return the Person node, or None if the page carries no profile data.

    @type may be a string or a list, so both forms are handled.
    """
    for node in nodes:
        node_type = node.get("@type")
        if node_type == "Person" or (
            isinstance(node_type, list) and "Person" in node_type
        ):
            return node
    return None
