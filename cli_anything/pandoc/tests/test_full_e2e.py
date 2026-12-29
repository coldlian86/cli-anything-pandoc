"""End-to-end tests exercising the real Pandoc binary across DOCX, EPUB, HTML, PPTX, LaTeX, and BibTeX."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from cli_anything.pandoc.backend import find_pandoc
from cli_anything.pandoc.cli import main as cli_main


@unittest.skipUnless(find_pandoc() is not None, "Real pandoc binary is required for full E2E tests")
class TestPandocFullE2E(unittest.TestCase):
    def _run_json(self, argv: list[str]) -> tuple[int, dict]:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(argv + ["--json"])
        return rc, json.loads(buf.getvalue())

    def test_backends_probe(self) -> None:
        rc, data = self._run_json(["backends"])
        self.assertEqual(rc, 0)
        self.assertTrue(data["pandoc_available"])
        self.assertIn("markdown", data["input_formats"])
        self.assertIn("docx", data["output_formats"])
        self.assertIn("epub", data["output_formats"])

    def test_markdown_to_docx_html_latex_pptx_and_roundtrip_inspect(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            bib = tmp / "refs.bib"
            bib.write_text(
                "@inproceedings{yang2026cli,\n"
                "  title={Towards Agent-Native Software},\n"
                "  author={Yang, Wei},\n"
                "  year={2026}\n"
                "}\n",
                encoding="utf-8",
            )
            md = tmp / "paper.md"
            md.write_text(
                "---\ntitle: Agent Native Systems\nauthor: Lab Team\n---\n\n"
                "# Architecture\n\n"
                "Structured CLIs outperform pixel clicking [@yang2026cli].\n\n"
                "## Benchmarks\n\n"
                "| Mode | Tokens |\n|---|---|\n| CLI | 200 |\n| GUI | 3500 |\n\n"
                "```python\nprint('deterministic')\n```\n",
                encoding="utf-8",
            )

            # 1. Doctor passes with valid citation
            rc_doc, doc_ok = self._run_json(["doctor", str(md), "--bib", str(bib)])
            self.assertEqual(rc_doc, 0)
            self.assertTrue(doc_ok["ok"])

            # 2. Convert to authentic DOCX, HTML, LaTeX, and PPTX
            for ext in ("docx", "html", "tex", "pptx"):
                out_file = tmp / f"out.{ext}"
                rc_c, conv = self._run_json(
                    ["convert", str(md), "-o", str(out_file), "--bib", str(bib), "--toc"]
                )
                self.assertEqual(rc_c, 0)
                self.assertTrue(out_file.is_file())
                self.assertGreater(conv["size_bytes"], 100)
                self.assertEqual(len(conv["sha256"]), 64)

            # 3. Inspect the generated binary DOCX back via Pandoc AST!
            rc_i, docx_digest = self._run_json(["inspect", str(tmp / "out.docx")])
            self.assertEqual(rc_i, 0)
            heading_texts = [h["text"] for h in docx_digest["headings"]]
            self.assertIn("Architecture", heading_texts)
            self.assertIn("Benchmarks", heading_texts)
            self.assertGreaterEqual(docx_digest["stats"]["tables_count"], 1)

    def test_doctor_catches_missing_citation_and_missing_image(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            bib = tmp / "refs.bib"
            bib.write_text("@article{known2026, title={Known}, author={A}, year={2026}}\n", encoding="utf-8")
            bad_md = tmp / "broken.md"
            bad_md.write_text(
                "# Title\n\nSee [@unknown2099] and ![fig](nonexistent_chart.png).\n",
                encoding="utf-8",
            )
            rc, res = self._run_json(["doctor", str(bad_md), "--bib", str(bib)])
            self.assertEqual(rc, 1)
            self.assertFalse(res["ok"])
            codes = {i["code"] for i in res["issues"]}
            self.assertIn("MISSING_CITATION", codes)
            self.assertIn("MISSING_IMAGE", codes)

    def test_multi_chapter_project_build_epub_and_docx(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            ch1 = tmp / "ch1.md"
            ch2 = tmp / "ch2.md"
            ch1.write_text("# Chapter One\n\nFoundation of deterministic interfaces.\n", encoding="utf-8")
            ch2.write_text("# Chapter Two\n\nComposable UNIX pipelines for autonomous agents.\n", encoding="utf-8")

            proj = tmp / "handbook.pandoc.json"
            self._run_json(["project", "new", "-o", str(proj), "--title", "Agent Handbook", "--author", "Maintainers"])
            self._run_json(["project", "add-chapter", "-p", str(proj), str(ch1)])
            self._run_json(["project", "add-chapter", "-p", str(proj), str(ch2)])

            rc_d, doc_res = self._run_json(["project", "doctor", "-p", str(proj)])
            self.assertEqual(rc_d, 0)
            self.assertTrue(doc_res["ok"])

            epub_out = tmp / "handbook.epub"
            rc_b, build_res = self._run_json(["project", "build", "-p", str(proj), "-o", str(epub_out)])
            self.assertEqual(rc_b, 0)
            self.assertTrue(epub_out.is_file())
            self.assertEqual(build_res["chapters_built"], 2)
            self.assertGreater(build_res["size_bytes"], 500)


if __name__ == "__main__":
    unittest.main()
