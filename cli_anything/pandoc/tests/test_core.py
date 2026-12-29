"""Unit tests for cli-anything-pandoc runnable without requiring the pandoc binary."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from cli_anything.pandoc.backend import analyze_pandoc_ast, parse_bib_keys, validate_digest
from cli_anything.pandoc.cli import main as cli_main
from cli_anything.pandoc.project import (
    add_chapter,
    create_project,
    redo_project,
    remove_chapter,
    reorder_chapter,
    set_project_meta,
    undo_project,
)


class TestPandocHarnessCore(unittest.TestCase):
    def test_analyze_synthetic_pandoc_ast_and_doctor_validation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "existing.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            bib = tmp / "refs.bib"
            bib.write_text("@article{smith2026,\n  title={Agent Native},\n  author={Smith}\n}\n", encoding="utf-8")

            ast_doc = {
                "pandoc-api-version": [1, 23, 1],
                "meta": {"title": {"t": "MetaString", "c": "Architecture Paper"}},
                "blocks": [
                    {
                        "t": "Header",
                        "c": [1, ["intro", [], []], [{"t": "Str", "c": "Introduction"}]],
                    },
                    {
                        "t": "Header",
                        "c": [3, ["skipped", [], []], [{"t": "Str", "c": "Skipped Level"}]],
                    },
                    {
                        "t": "Para",
                        "c": [
                            {"t": "Str", "c": "Hello"},
                            {"t": "Space"},
                            {
                                "t": "Cite",
                                "c": [
                                    [{"citationId": "smith2026"}, {"citationId": "missing2027"}],
                                    [{"t": "Str", "c": "[@smith2026; @missing2027]"}],
                                ],
                            },
                            {"t": "Image", "c": [["", [], []], [{"t": "Str", "c": "ok"}], ["existing.png", ""]]},
                            {"t": "Image", "c": [["", [], []], [{"t": "Str", "c": "bad"}], ["missing.png", ""]]},
                            {"t": "Link", "c": [["", [], []], [{"t": "Str", "c": "broken"}], ["", ""]]},
                        ],
                    },
                    {"t": "CodeBlock", "c": [["", ["python"], []], "print(1)"]},
                    {"t": "Table", "c": []},
                ],
            }

            digest = analyze_pandoc_ast(ast_doc, base_dir=tmp)
            self.assertEqual(digest["metadata"]["title"], "Architecture Paper")
            self.assertEqual(digest["stats"]["headings_count"], 2)
            self.assertEqual(digest["stats"]["images_count"], 2)
            self.assertEqual(digest["stats"]["citations_count"], 2)
            self.assertEqual(digest["stats"]["code_blocks_count"], 1)
            self.assertEqual(digest["stats"]["tables_count"], 1)
            self.assertEqual(digest["code_languages"], {"python": 1})

            bib_keys = parse_bib_keys(bib)
            self.assertEqual(bib_keys, {"smith2026"})

            issues = validate_digest(digest, known_bib_keys=bib_keys)
            codes = {i["code"] for i in issues}
            self.assertEqual(codes, {"MISSING_IMAGE", "EMPTY_LINK", "HEADING_LEVEL_SKIP", "MISSING_CITATION"})

    def test_csl_json_bib_parsing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            csl = Path(td) / "refs.json"
            csl.write_text(json.dumps([{"id": "eth2026", "type": "article-journal"}]), encoding="utf-8")
            self.assertEqual(parse_bib_keys(csl), {"eth2026"})

    def test_stateful_project_lifecycle_and_undo_redo(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            c1 = tmp / "01.md"
            c2 = tmp / "02.md"
            c3 = tmp / "03.md"
            for p in (c1, c2, c3):
                p.write_text(f"# {p.stem}\nBody.\n", encoding="utf-8")

            proj = tmp / "book.pandoc.json"
            create_project(proj, title="Initial Title", author="Alice")
            add_chapter(proj, str(c1))
            add_chapter(proj, str(c2))
            add_chapter(proj, str(c3))

            reord = reorder_chapter(proj, 2, 0)
            self.assertEqual(reord["project"]["chapters"], ["03.md", "01.md", "02.md"])

            set_project_meta(proj, "title", "Updated Title")
            rem = remove_chapter(proj, "01.md")
            self.assertEqual(rem["project"]["chapters"], ["03.md", "02.md"])

            # Undo removal -> restores 01.md
            u1 = undo_project(proj)
            self.assertTrue(u1["ok"])
            self.assertEqual(u1["project"]["chapters"], ["03.md", "01.md", "02.md"])

            # Undo title change -> restores Initial Title
            u2 = undo_project(proj)
            self.assertEqual(u2["project"]["title"], "Initial Title")

            # Redo title change -> Updated Title
            r1 = redo_project(proj)
            self.assertTrue(r1["ok"])
            self.assertEqual(r1["project"]["title"], "Updated Title")

    def test_cli_project_json_flag_positions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            proj = tmp / "demo.pandoc.json"

            buf1 = io.StringIO()
            with redirect_stdout(buf1):
                rc1 = cli_main(["--json", "project", "new", "-o", str(proj), "--title", "CLI Test"])
            self.assertEqual(rc1, 0)
            d1 = json.loads(buf1.getvalue())
            self.assertTrue(d1["ok"])

            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = cli_main(["project", "info", "-p", str(proj), "--json"])
            self.assertEqual(rc2, 0)
            d2 = json.loads(buf2.getvalue())
            self.assertEqual(d2["title"], "CLI Test")


if __name__ == "__main__":
    unittest.main()
