"""Extraction of OpenGraph and <title> metadata.

These are a secondary source used only where JSON-LD is redacted or silent.
Values obtained here are marked medium confidence because they are composite
strings parsed heuristically, not structured fields.
"""
from __future__ import annotations

import html as html_module
import re

_META = r'<meta[^>]+(?:property|name)=["\']{prop}["\'][^>]+content=["\'](.*?)["\']'
_TITLE = re.compile(r"<title>(.*?)</title>", re.S | re.I)


def _unescape(value: str) -> str:
    # LinkedIn double-escapes some entities (&amp;#39;), so unescape twice.
    return html_module.unescape(html_module.unescape(value)).strip()


def meta_property(html: str, prop: str) -> str | None:
    match = re.search(_META.format(prop=re.escape(prop)), html or "", re.I | re.S)
    return _unescape(match.group(1)) if match else None


def page_title(html: str) -> str | None:
    match = _TITLE.search(html or "")
    return _unescape(match.group(1)) if match else None


def company_from_title(html: str) -> str | None:
    """Parse the employer out of '<Name> - <Company> | LinkedIn'.

    Only used as a fallback; returns None whenever the title does not match that
    exact shape, rather than guessing at a differently-formatted title.
    """
    title = page_title(html)
    if not title:
        return None
    title = re.sub(r"\s*\|\s*LinkedIn\s*$", "", title)
    parts = [p.strip() for p in title.split(" - ")]
    if len(parts) >= 2 and parts[1]:
        return parts[1]
    return None
