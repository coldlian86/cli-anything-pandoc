# AGENTS.md — Repository Guide for AI Coding Agents

## Overview
`cli-anything-pandoc` is a zero-Python-dependency agent-native CLI harness around the authentic `pandoc` document engine, conforming to the `CLI-Anything` standalone specification.

## Package Layout
- `cli_anything/pandoc/backend.py`: Subprocess integration with `pandoc`, JSON AST analyzer, BibTeX/CSL key verifier, pre-flight `doctor`, and SHA-256 verified converter.
- `cli_anything/pandoc/project.py`: Stateful multi-chapter `*.pandoc.json` workspace with 30-step Undo/Redo stack.
- `cli_anything/pandoc/cli.py`: CLI entrypoint (`backends`, `inspect`, `doctor`, `convert`, `project`, `repl`) supporting `--json` on all commands.
- `cli_anything/pandoc/skills/SKILL.md`: Packaged AI skill specification (mirrored at `skills/cli-anything-pandoc/SKILL.md`).
- `cli_anything/pandoc/tests/test_core.py`: Unit tests runnable without `pandoc` installed.
- `cli_anything/pandoc/tests/test_full_e2e.py`: End-to-end tests exercising the real `pandoc` binary across DOCX, EPUB, HTML, PPTX, LaTeX, and BibTeX.

## Verification Commands
```bash
python3 -m unittest cli_anything.pandoc.tests.test_core -v
python3 -m unittest cli_anything.pandoc.tests.test_full_e2e -v
python3 -m cli_anything.pandoc --json backends
```
