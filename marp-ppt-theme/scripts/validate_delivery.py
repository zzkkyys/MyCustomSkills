#!/usr/bin/env python3
"""Validate a final Marp artifact and ensure QA page images were cleaned up."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import zipfile
from pathlib import Path

from validate_deck import FRONTMATTER_RE, split_slides, strip_code_examples


PPTX_SLIDE_RE = re.compile(r"^ppt/slides/slide(\d+)\.xml$")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("deck", type=Path, help="Source Marp Markdown deck")
    parser.add_argument("--artifact", type=Path, required=True, help="Final exported artifact")
    parser.add_argument("--strict", action="store_true", help="Treat source warnings as errors")
    parser.add_argument(
        "--require-numbered-titles",
        action="store_true",
        help="Require exactly one sequentially numbered H1 per slide",
    )
    parser.add_argument(
        "--max-heading-level",
        type=int,
        choices=range(1, 7),
        metavar="N",
        help="Reject Markdown headings deeper than level N",
    )
    parser.add_argument(
        "--allow-page-images",
        action="store_true",
        help="Allow <deck-stem>-pages.NNN PNG/JPG files beside the source",
    )
    return parser.parse_args()


def count_source_slides(deck: Path) -> int:
    text = strip_code_examples(deck.read_text(encoding="utf-8"))
    frontmatter_match = FRONTMATTER_RE.search(text)
    return len(split_slides(text, frontmatter_match))


def validate_source(args: argparse.Namespace, deck: Path) -> int:
    validator = Path(__file__).with_name("validate_deck.py")
    command = [sys.executable, str(validator), str(deck)]
    if args.strict:
        command.append("--strict")
    if args.require_numbered_titles:
        command.append("--require-numbered-titles")
    if args.max_heading_level is not None:
        command.extend(["--max-heading-level", str(args.max_heading_level)])
    return subprocess.run(command, check=False).returncode


def validate_pptx(path: Path, expected_count: int) -> list[str]:
    errors: list[str] = []
    try:
        with zipfile.ZipFile(path) as archive:
            numbers = sorted(
                int(match.group(1))
                for name in archive.namelist()
                if (match := PPTX_SLIDE_RE.fullmatch(name))
            )
    except zipfile.BadZipFile:
        return [f"artifact is not a valid PPTX zip archive: {path}"]

    expected_numbers = list(range(1, expected_count + 1))
    if numbers != expected_numbers:
        errors.append(
            f"PPTX slide sequence does not match source: expected {expected_numbers}, got {numbers}"
        )
    return errors


def find_page_images(deck: Path) -> list[Path]:
    images: list[Path] = []
    for suffix in ("png", "jpg", "jpeg"):
        pattern = re.compile(
            rf"^{re.escape(deck.stem)}-pages\.\d+\.{suffix}$",
            re.IGNORECASE,
        )
        images.extend(
            path
            for path in deck.parent.glob(f"{deck.stem}-pages.*.{suffix}")
            if pattern.fullmatch(path.name)
        )
    return sorted(images)


def main() -> int:
    args = parse_args()
    deck = args.deck.expanduser().resolve()
    artifact = args.artifact.expanduser().resolve()
    if not deck.is_file():
        print(f"ERROR: deck not found: {deck}")
        return 2
    if validate_source(args, deck) != 0:
        print("ERROR: source deck did not pass the configured static gate")
        return 1

    errors: list[str] = []
    if not artifact.is_file():
        errors.append(f"artifact not found: {artifact}")
    elif artifact.stat().st_size == 0:
        errors.append(f"artifact is empty: {artifact}")

    expected_count = count_source_slides(deck)
    if artifact.is_file() and artifact.suffix.lower() == ".pptx":
        errors.extend(validate_pptx(artifact, expected_count))

    if not args.allow_page_images:
        page_images = find_page_images(deck)
        if page_images:
            errors.append(
                f"found {len(page_images)} QA page image(s) beside the source; "
                "remove them or pass --allow-page-images for an intentional image deliverable"
            )

    for error in errors:
        print(f"ERROR: {error}")
    if errors:
        return 1
    print(
        f"OK: delivery artifact {artifact} matches a {expected_count}-slide source "
        "and no unintended QA page images remain"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
