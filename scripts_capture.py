#!/usr/bin/env python3
"""Capture a LinkedIn public profile page into app/samples/.

Run this from a connection LinkedIn is not currently soft-blocking:

    python scripts_capture.py sumanth-gonal-671740287

The captured page is then servable via ?source=sample. Verify the result before
committing -- a soft-blocked response is a small error page, not a profile.
"""
import pathlib
import sys

import httpx

from app.config import USER_AGENT

DEST = pathlib.Path(__file__).parent / "app" / "samples"


def main(vanity: str) -> int:
    url = f"https://www.linkedin.com/in/{vanity}"
    response = httpx.get(
        url,
        headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
        follow_redirects=True,
        timeout=30,
    )
    if response.status_code in (429, 999):
        print(f"HTTP {response.status_code}: this IP is soft-blocked. Try later.")
        return 1
    if response.status_code != 200:
        print(f"HTTP {response.status_code}: not captured.")
        return 1
    if "application/ld+json" not in response.text:
        print("Page has no JSON-LD -- likely an interstitial. Not saved.")
        return 1

    DEST.mkdir(parents=True, exist_ok=True)
    path = DEST / f"{vanity}.html"
    path.write_text(response.text, encoding="utf-8")
    print(f"Saved {path} ({len(response.text):,} bytes)")
    print(f"Test: /v1/profile?url={url}&source=sample")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
