#!/usr/bin/env python3
"""Deterministically grade the Marp source produced by an eval case."""

from __future__ import annotations

import re
import sys
from pathlib import Path


FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.DOTALL)
HEADING_RE = re.compile(r"(?m)^(#{1,6})\s+(.+?)\s*$")
NUMBER_RE = re.compile(r"^(\d{1,3})(?:[\s.、:：-]+)(?=\S)")
FORBIDDEN_AUDIENCE_META = (
    "旧稿",
    "过期内容",
    "修订说明",
    "变更日志",
)


def strip_code(text: str) -> str:
    output: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            output.append("")
        elif in_fence:
            output.append("")
        else:
            output.append(line)
    return "\n".join(output)


def fail(message: str) -> int:
    print(f"FAIL: {message}")
    return 1


def main() -> int:
    deck = Path("deck/talk.md")
    theme = Path("deck/themes/blue.css")
    if not deck.is_file():
        return fail("missing deck/talk.md")
    if not theme.is_file():
        return fail("missing deck/themes/blue.css")

    text = deck.read_text(encoding="utf-8")
    frontmatter = FRONTMATTER_RE.search(text)
    if not frontmatter:
        return fail("missing YAML frontmatter")
    config = frontmatter.group(1)
    for required in ("marp: true", "theme: blue", "size: 16:9"):
        if required not in config:
            return fail(f"frontmatter missing {required}")

    body = strip_code(text[frontmatter.end() :])
    slides = re.split(r"(?m)^---\s*$", body)
    expected_count_path = Path("expected-slide-count.txt")
    if expected_count_path.is_file():
        expected_count = int(expected_count_path.read_text(encoding="utf-8").strip())
        if len(slides) != expected_count:
            return fail(f"expected {expected_count} slides, found {len(slides)}")

    for slide_number, slide in enumerate(slides, start=1):
        headings = HEADING_RE.findall(slide)
        if any(len(marks) > 3 for marks, _ in headings):
            return fail(f"slide {slide_number} contains a heading deeper than H3")
        h1_titles = [title for marks, title in headings if len(marks) == 1]
        if len(h1_titles) != 1:
            return fail(
                f"slide {slide_number} must contain exactly one H1, found {len(h1_titles)}"
            )
        match = NUMBER_RE.match(h1_titles[0].strip())
        if not match or int(match.group(1)) != slide_number:
            return fail(f"slide {slide_number} has a missing or incorrect title number")

    for phrase in FORBIDDEN_AUDIENCE_META:
        if phrase in body:
            return fail(f"audience-facing deck contains internal revision phrase: {phrase}")

    required_keywords_path = Path("required-deck-keywords.txt")
    if required_keywords_path.is_file():
        required_keywords = [
            line.strip()
            for line in required_keywords_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        missing_keywords = [
            keyword for keyword in required_keywords if keyword not in body
        ]
        if missing_keywords:
            return fail(f"deck is missing required topic keyword(s): {missing_keywords}")

    qa_images = [
        path
        for suffix in ("png", "jpg", "jpeg")
        for path in deck.parent.glob(f"{deck.stem}-pages.*.{suffix}")
    ]
    if qa_images:
        return fail(f"found {len(qa_images)} leftover QA page image(s)")

    print(f"PASS: {len(slides)} slides satisfy numbering, heading, and cleanup rules")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
