# PANDOC.md — Agent-Native Harness Architecture SOP

## Target Software
**Pandoc** (Universal Document Converter — Markdown, DOCX, HTML, LaTeX, EPUB, PPTX, RST, MediaWiki, BibTeX/CSL).

## Why Agents Need a Harness Over Raw `pandoc`
Raw `pandoc` exposes 150+ stateless command-line flags, emits unstructured plain-text `stderr` warnings, lacks pre-flight missing-asset or undefined-citation checks, and requires external glue scripts to assemble multi-chapter books or inspect binary `.docx`/`.epub` files without blowing up an LLM's context window.

`cli-anything-pandoc` wraps the authentic `pandoc` binary into an agent-native interface:
1. **Token-Efficient AST Digest (`inspect`)**: Invokes `pandoc -t json` and distills the native Pandoc AST into a compact JSON digest (frontmatter metadata, heading hierarchy, word/token counts, local image existence checks, links, `@citekey` list, code languages, math/table counts).
2. **Pre-Flight Document Validator (`doctor`)**: Cross-checks every local image path on disk, verifies every `@citationId` against `.bib` / CSL-JSON bibliography files, and flags heading level jumps (`H1 -> H3`) or empty links before conversion.
3. **Stateful Multi-Chapter Workspace (`project`)**: Maintains `*.pandoc.json` workspaces with chapter ordering, metadata overrides, bibliography bindings, and a 30-step **Undo / Redo** stack (`undo`, `redo`) plus an interactive `repl`.
4. **Universal `--json` Contract**: Every command supports `--json` (before or after subcommands) and returns deterministic typed JSON with SHA-256 output checksums.
