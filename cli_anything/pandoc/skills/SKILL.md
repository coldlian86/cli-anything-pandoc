---
name: cli-anything-pandoc
description: Agent-native CLI harness for Pandoc universal document conversion (DOCX, EPUB, HTML, LaTeX, PPTX, Markdown), token-efficient JSON AST inspection, pre-flight citation and image validation, and stateful multi-chapter builds with undo/redo.
---

# cli-anything-pandoc Skill

Use `cli-anything-pandoc` whenever an AI agent needs to inspect `.docx`/`.epub`/`.tex`/`.md` documents without dumping raw binaries into context, verify local images and BibTeX `@citations` before building, or assemble and convert multi-chapter documents into DOCX, EPUB, HTML, LaTeX, or PPTX.

## Core Commands (Always Pass `--json` for Machine Consumption)

1. **Check Installed Pandoc & PDF Engines**:
   ```bash
   cli-anything-pandoc --json backends
   ```

2. **Inspect Any Document into a Token-Efficient AST Digest**:
   ```bash
   cli-anything-pandoc inspect report.docx --json
   ```
   Returns metadata, heading outline, word/token counts, local image existence, links, and `@citekey` references.

3. **Pre-Flight Document Doctor (Images, BibTeX Citations, Heading Hierarchy)**:
   ```bash
   cli-anything-pandoc doctor paper.md --bib references.bib --json
   ```

4. **Single-Command Authentic Conversion (with SHA-256 Verification)**:
   ```bash
   cli-anything-pandoc convert draft.md -o deliverable.docx --toc --bib references.bib --json
   ```

5. **Stateful Multi-Chapter Project Workspace (with Undo / Redo)**:
   ```bash
   cli-anything-pandoc project new -o book.pandoc.json --title "Agent Infrastructure Guide" --author "Team" --bib refs.bib --json
   cli-anything-pandoc project add-chapter -p book.pandoc.json chapters/01_intro.md --json
   cli-anything-pandoc project add-chapter -p book.pandoc.json chapters/02_arch.md --json
   cli-anything-pandoc project doctor -p book.pandoc.json --json
   cli-anything-pandoc project build -p book.pandoc.json -o dist/book.epub --json
   ```
