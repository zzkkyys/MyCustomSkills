#!/usr/bin/env python3
"""Regression tests for the Marp skill's deterministic gates."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
VALIDATE_DECK = SKILL_ROOT / "scripts" / "validate_deck.py"
RENDER_DECK = SKILL_ROOT / "scripts" / "render_deck.py"
VALIDATE_DELIVERY = SKILL_ROOT / "scripts" / "validate_delivery.py"


def write_deck(root: Path, slides: list[str]) -> Path:
    (root / "themes").mkdir(parents=True)
    (root / "themes" / "blue.css").write_text(
        "/* @theme blue */\n", encoding="utf-8"
    )
    deck = root / "talk.md"
    body = "\n\n---\n\n".join(slides)
    deck.write_text(
        "---\nmarp: true\ntheme: blue\nsize: 16:9\n---\n\n" + body + "\n",
        encoding="utf-8",
    )
    return deck


def run_script(script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script), *args],
        check=False,
        capture_output=True,
        text=True,
    )


class ValidateDeckTests(unittest.TestCase):
    def test_accepts_numbered_titles_and_three_heading_levels(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            deck = write_deck(
                Path(directory),
                [
                    "# 01 首页\n\n## 副标题",
                    "# 02 方法\n\n### 分组",
                    "# 03 结论",
                ],
            )
            result = run_script(
                VALIDATE_DECK,
                str(deck),
                "--require-numbered-titles",
                "--max-heading-level",
                "3",
                "--strict",
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_rejects_gap_in_title_numbers(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            deck = write_deck(
                Path(directory),
                ["# 01 首页", "# 03 跳号"],
            )
            result = run_script(
                VALIDATE_DECK,
                str(deck),
                "--require-numbered-titles",
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("expected 2", result.stdout)

    def test_rejects_heading_deeper_than_configured_level(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            deck = write_deck(
                Path(directory),
                ["# 01 首页", "# 02 方法\n\n#### 过深标题"],
            )
            result = run_script(
                VALIDATE_DECK,
                str(deck),
                "--max-heading-level",
                "3",
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("H4 exceeds configured maximum H3", result.stdout)

    def test_strict_mode_rejects_debug_layout(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            deck = write_deck(
                root,
                ["<!-- _class: debug-layout -->\n\n# 01 调试页", "# 02 结束"],
            )
            (root / "themes" / "blue.css").write_text(
                "/* @theme blue */\n.debug-layout { outline: 1px solid red; }\n",
                encoding="utf-8",
            )
            result = run_script(VALIDATE_DECK, str(deck), "--strict")
            self.assertEqual(result.returncode, 1)
            self.assertIn("remove 'debug-layout'", result.stdout)


class RenderDeckTests(unittest.TestCase):
    def test_force_replaces_only_matching_numbered_image_sequence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            deck = write_deck(root, ["# 01 首页", "# 02 结束"])
            output = root / "qa" / "talk-pages.png"
            output.parent.mkdir()
            stale_first = output.parent / "talk-pages.001.png"
            stale_high = output.parent / "talk-pages.004.png"
            unrelated = output.parent / "talk-pages.cover.png"
            stale_first.write_bytes(b"old")
            stale_high.write_bytes(b"old")
            unrelated.write_bytes(b"keep")

            fake_marp = root / "fake-marp"
            fake_marp.write_text(
                "#!/usr/bin/env python3\n"
                "import sys\n"
                "from pathlib import Path\n"
                "args = sys.argv[1:]\n"
                "output = Path(args[args.index('-o') + 1])\n"
                "page = output.with_name(f'{output.stem}.001{output.suffix}')\n"
                "page.write_bytes(b'new')\n",
                encoding="utf-8",
            )
            fake_marp.chmod(0o755)

            result = run_script(
                RENDER_DECK,
                str(deck),
                "--format",
                "images",
                "--output",
                str(output),
                "--trusted",
                "--force",
                "--marp-command",
                str(fake_marp),
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(stale_first.read_bytes(), b"new")
            self.assertFalse(stale_high.exists())
            self.assertTrue(unrelated.exists())


class ValidateDeliveryTests(unittest.TestCase):
    def write_pptx(self, path: Path, slide_numbers: list[int]) -> None:
        with zipfile.ZipFile(path, "w") as archive:
            for number in slide_numbers:
                archive.writestr(f"ppt/slides/slide{number}.xml", "<p:sld/>")

    def test_accepts_matching_pptx_without_qa_images(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            deck = write_deck(root, ["# 01 首页", "# 02 结束"])
            artifact = root / "talk.pptx"
            self.write_pptx(artifact, [1, 2])
            result = run_script(
                VALIDATE_DELIVERY,
                str(deck),
                "--artifact",
                str(artifact),
                "--require-numbered-titles",
                "--max-heading-level",
                "3",
                "--strict",
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_rejects_leftover_qa_images(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            deck = write_deck(root, ["# 01 首页"])
            artifact = root / "talk.pptx"
            self.write_pptx(artifact, [1])
            (root / "talk-pages.001.png").write_bytes(b"qa")
            result = run_script(
                VALIDATE_DELIVERY,
                str(deck),
                "--artifact",
                str(artifact),
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("QA page image", result.stdout)

    def test_rejects_pptx_page_count_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            deck = write_deck(root, ["# 01 首页", "# 02 结束"])
            artifact = root / "talk.pptx"
            self.write_pptx(artifact, [1])
            result = run_script(
                VALIDATE_DELIVERY,
                str(deck),
                "--artifact",
                str(artifact),
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("PPTX slide sequence does not match source", result.stdout)


if __name__ == "__main__":
    unittest.main()
