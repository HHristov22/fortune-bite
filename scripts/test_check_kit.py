"""Regression checks for instructions in nested project directories."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

if __package__:
    from . import check_kit
else:
    import check_kit


class GuideChecks(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.guide = self.root / "apps/api/AGENTS.md"
        self.guide.parent.mkdir(parents=True)
        for field, value in (("ROOT", self.root), ("errors", [])):
            scope = patch.object(check_kit, field, value)
            scope.start()
            self.addCleanup(scope.stop)

    def check(self, text):
        self.guide.write_text(text, encoding="utf-8")
        check_kit.check_guides([self.guide])
        return check_kit.errors

    def test_discovers_unstaged_guides_except_ignored_and_generated_files(self):
        # Keep the fixture inside this checkout so Git applies the project's ignore rules.
        with TemporaryDirectory(dir=Path(__file__).parent, prefix="kit tests ") as tmp:
            root = Path(tmp).resolve()
            keep = {root / "AGENTS.md", root / "new feature/nested/AGENTS.md"}
            for file in keep | {
                root / "node_modules/AGENTS.md",
                root / "generated/AGENTS.md",
                root / "ignored/AGENTS.md",
            }:
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text("# Guide", encoding="utf-8")
            (root / ".gitignore").write_text("ignored/\n", encoding="utf-8")
            self.assertEqual(set(check_kit.agent_guides(root)), keep)

    def test_relative_paths_headings_and_code_examples(self):
        (self.root / "guide details.md").write_text(
            "## Първи стъпки\n", encoding="utf-8"
        )
        self.assertEqual(
            self.check(
                "# API\n[тук](#api) [директория](../)\n"
                "[документ](../../guide%20details.md#първи-стъпки)\n"
                "[сайт](https://example.test/) `[пример](missing.md)`\n"
                "````md\n```\n[пример](missing.md)\n````\n"
            ),
            [],
        )

    def test_errors_identify_source_and_line_without_link_values(self):
        errors = self.check(
            "# API\n[`файл`](missing.md?key=private-value)\n"
            "[раздел](#missing)\n[папка](absent/)\n[счупена](here\n"
        )
        self.assertEqual(len(errors), 4)
        for number, error in enumerate(errors, 2):
            self.assertIn(f"apps/api/AGENTS.md:{number}", error)
            self.assertNotIn("private-value", error)

    def test_empty_guide(self):
        self.assertIn("празни инструкции", self.check("   \n")[0])

    def test_invalid_json_and_unclosed_fence(self):
        errors = self.check("~~~json\nprivate-value\n~~~\n```sh\n")
        self.assertEqual(len(errors), 2)
        self.assertIn("AGENTS.md:2", errors[0])
        self.assertIn("AGENTS.md:4", errors[1])
        self.assertNotIn("private-value", str(errors))


if __name__ == "__main__":
    unittest.main()
