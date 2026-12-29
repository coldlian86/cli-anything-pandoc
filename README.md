# cli-anything-pandoc

**Agent-Native CLI Harness for Pandoc — Token-efficient AST inspection, pre-flight BibTeX & image validation, and stateful multi-chapter DOCX / EPUB / LaTeX / PPTX / HTML builds.**

[简体中文](./README_CN.md) | [Architecture SOP](./PANDOC.md) | [Agent Skill](./cli_anything/pandoc/skills/SKILL.md)

Built in full compliance with the **CLI-Anything** standalone harness specification: zero Python runtime dependencies, authentic `pandoc` backend execution, universal `--json` structured output, stateful `*.pandoc.json` workspace with 30-step Undo/Redo, and 100% passing unit + real-backend E2E tests.

## Why `cli-anything-pandoc` Instead of Raw `pandoc`?

| Capability | Raw `pandoc` | `cli-anything-pandoc` |
| :--- | :--- | :--- |
| **Output for AI Agents** | Unstructured `stderr` text, exit codes | Universal `--json` with byte sizes, SHA-256 checksums, and elapsed ms |
| **Inspecting `.docx` / `.epub` / `.tex`** | Dumps verbose raw Pandoc JSON AST | `inspect --json`: compact heading tree, metadata, word/token count, links, images, `@citations` |
| **Pre-Flight Error Prevention** | Silently renders `[?]` on missing citekeys or broken images | `doctor --bib refs.bib --json`: catches `MISSING_IMAGE`, `MISSING_CITATION`, `HEADING_LEVEL_SKIP`, `EMPTY_LINK` before building |
| **Multi-Chapter Books & Reports** | Stateless ad-hoc shell scripts | `project` workspace (`add-chapter`, `reorder`, `set-meta`, `undo`, `redo`, `doctor`, `build`) + interactive `repl` |

## Installation

Requires Python 3.10+ and `pandoc` (`brew install pandoc` on macOS, `apt install pandoc` on Ubuntu/Debian):

```bash
pip install .
```

## Quick Start

```bash
# 1. Probe Pandoc version, supported input/output formats, and PDF engines
cli-anything-pandoc --json backends

# 2. Inspect any document (.md, .docx, .epub, .html, .tex) into a compact JSON digest
cli-anything-pandoc inspect manuscript.docx --json

# 3. Pre-flight check local image paths, BibTeX citekeys, and heading hierarchy
cli-anything-pandoc doctor paper.md --bib refs.bib --json

# 4. Convert with citeproc, TOC, and SHA-256 artifact verification
cli-anything-pandoc convert paper.md -o paper.docx --toc --bib refs.bib --json

# 5. Stateful multi-chapter project workflow with Undo/Redo
cli-anything-pandoc project new -o guide.pandoc.json --title "Engineering Handbook" --author "Editorial" --json
cli-anything-pandoc project add-chapter -p guide.pandoc.json ch01.md --json
cli-anything-pandoc project add-chapter -p guide.pandoc.json ch02.md --json
cli-anything-pandoc project undo -p guide.pandoc.json --json
cli-anything-pandoc project redo -p guide.pandoc.json --json
cli-anything-pandoc project build -p guide.pandoc.json -o handbook.epub --json
```

## Running Tests

```bash
# Unit tests (no pandoc binary required)
python3 -m unittest cli_anything.pandoc.tests.test_core -v

# Authentic Pandoc backend E2E tests (DOCX, EPUB, HTML, PPTX, LaTeX, BibTeX)
python3 -m unittest cli_anything.pandoc.tests.test_full_e2e -v
```

## License

MIT License
