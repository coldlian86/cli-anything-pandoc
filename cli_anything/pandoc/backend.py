"""Authentic Pandoc subprocess backend, AST inspector, BibTeX verifier, and converter."""

from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

PDF_ENGINES = ("xelatex", "pdflatex", "lualatex", "typst", "weasyprint", "wkhtmltopdf", "tectonic")
BIB_ENTRY_RE = re.compile(r"@\w+\s*\{\s*([^,\s}]+)\s*,")


def find_pandoc() -> str | None:
    """Locate the pandoc executable on PATH or standard install locations."""
    found = shutil.which("pandoc")
    if found:
        return found
    for candidate in ("/opt/homebrew/bin/pandoc", "/usr/local/bin/pandoc", "/usr/bin/pandoc"):
        if Path(candidate).is_file():
            return candidate
    return None


def require_pandoc() -> str:
    exe = find_pandoc()
    if not exe:
        raise RuntimeError("Pandoc executable not found. Install pandoc (e.g., brew install pandoc / apt install pandoc).")
    return exe


def probe_backends() -> dict[str, Any]:
    """Probe installed Pandoc version, formats, scripting support, and PDF engines."""
    exe = find_pandoc()
    available_pdf = [eng for eng in PDF_ENGINES if shutil.which(eng)]
    if not exe:
        return {
            "pandoc_available": False,
            "pandoc_path": None,
            "version": None,
            "input_formats_count": 0,
            "output_formats_count": 0,
            "input_formats": [],
            "output_formats": [],
            "pdf_engines": available_pdf,
        }

    ver_proc = subprocess.run([exe, "--version"], capture_output=True, text=True, check=True)
    first_line = ver_proc.stdout.splitlines()[0].strip() if ver_proc.stdout else ""
    version_str = first_line.replace("pandoc", "").strip()

    in_proc = subprocess.run([exe, "--list-input-formats"], capture_output=True, text=True, check=True)
    out_proc = subprocess.run([exe, "--list-output-formats"], capture_output=True, text=True, check=True)
    in_fmts = [x.strip() for x in in_proc.stdout.splitlines() if x.strip()]
    out_fmts = [x.strip() for x in out_proc.stdout.splitlines() if x.strip()]

    return {
        "pandoc_available": True,
        "pandoc_path": exe,
        "version": version_str,
        "banner": ver_proc.stdout.splitlines()[:3],
        "input_formats_count": len(in_fmts),
        "output_formats_count": len(out_fmts),
        "input_formats": in_fmts,
        "output_formats": out_fmts,
        "pdf_engines": available_pdf,
    }


def _stringify_inlines(inlines: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for node in inlines:
        if not isinstance(node, dict):
            continue
        t = node.get("t")
        c = node.get("c")
        if t in ("Str", "Code"):
            if isinstance(c, str):
                parts.append(c)
            elif isinstance(c, list) and len(c) >= 2 and isinstance(c[1], str):
                parts.append(c[1])
        elif t in ("Space", "SoftBreak", "LineBreak"):
            parts.append(" ")
        elif t == "Math" and isinstance(c, list) and len(c) >= 2:
            parts.append(str(c[1]))
        elif t in ("Emph", "Strong", "Strikeout", "Superscript", "Subscript", "SmallCaps") and isinstance(c, list):
            parts.append(_stringify_inlines(c))
        elif t == "Quoted" and isinstance(c, list) and len(c) >= 2 and isinstance(c[1], list):
            parts.append(_stringify_inlines(c[1]))
        elif t in ("Link", "Image") and isinstance(c, list) and len(c) >= 2 and isinstance(c[1], list):
            parts.append(_stringify_inlines(c[1]))
        elif t == "Span" and isinstance(c, list) and len(c) >= 2 and isinstance(c[1], list):
            parts.append(_stringify_inlines(c[1]))
        elif t == "Cite" and isinstance(c, list) and len(c) >= 2 and isinstance(c[1], list):
            parts.append(_stringify_inlines(c[1]))
    return "".join(parts).strip()


def _extract_meta_value(val: Any) -> Any:
    if not isinstance(val, dict):
        return val
    t = val.get("t")
    c = val.get("c")
    if t in ("MetaString", "MetaBool"):
        return c
    if t == "MetaInlines" and isinstance(c, list):
        return _stringify_inlines(c)
    if t == "MetaBlocks" and isinstance(c, list):
        texts = []
        for b in c:
            if isinstance(b, dict) and isinstance(b.get("c"), list):
                texts.append(_stringify_inlines(b["c"]))
        return " ".join(x for x in texts if x)
    if t == "MetaList" and isinstance(c, list):
        return [_extract_meta_value(item) for item in c]
    if t == "MetaMap" and isinstance(c, dict):
        return {k: _extract_meta_value(v) for k, v in c.items()}
    return str(c)


def analyze_pandoc_ast(ast_doc: dict[str, Any], base_dir: Path | None = None) -> dict[str, Any]:
    """Extract structured outline, assets, citations, and token stats from a Pandoc JSON AST."""
    meta_raw = ast_doc.get("meta") or {}
    meta = {k: _extract_meta_value(v) for k, v in meta_raw.items()}

    headings: list[dict[str, Any]] = []
    links: list[dict[str, str]] = []
    images: list[dict[str, Any]] = []
    citations: set[str] = set()
    code_languages: dict[str, int] = {}
    plain_chunks: list[str] = []
    math_count = 0
    tables_count = 0
    code_blocks_count = 0

    def walk_inlines(nodes: list[Any]) -> None:
        nonlocal math_count
        for node in nodes:
            if not isinstance(node, dict):
                continue
            t = node.get("t")
            c = node.get("c")
            if t == "Str" and isinstance(c, str):
                plain_chunks.append(c)
            elif t in ("Space", "SoftBreak", "LineBreak"):
                plain_chunks.append(" ")
            elif t == "Code" and isinstance(c, list) and len(c) >= 2:
                plain_chunks.append(str(c[1]))
            elif t == "Math":
                math_count += 1
                if isinstance(c, list) and len(c) >= 2:
                    plain_chunks.append(str(c[1]))
            elif t == "Link" and isinstance(c, list) and len(c) >= 3:
                label = _stringify_inlines(c[1]) if isinstance(c[1], list) else ""
                target = c[2][0] if isinstance(c[2], list) and c[2] else ""
                links.append({"text": label, "url": str(target)})
                if isinstance(c[1], list):
                    walk_inlines(c[1])
            elif t == "Image" and isinstance(c, list) and len(c) >= 3:
                alt = _stringify_inlines(c[1]) if isinstance(c[1], list) else ""
                src = str(c[2][0]) if isinstance(c[2], list) and c[2] else ""
                is_remote = src.startswith(("http://", "https://", "data:"))
                exists = True
                if not is_remote and src:
                    cand = (base_dir / src) if base_dir else Path(src)
                    exists = cand.exists()
                images.append(
                    {
                        "src": src,
                        "alt": alt,
                        "is_remote": is_remote,
                        "exists_on_disk": exists,
                    }
                )
            elif t == "Cite" and isinstance(c, list) and len(c) >= 2:
                cite_list = c[0] if isinstance(c[0], list) else []
                for item in cite_list:
                    if isinstance(item, dict) and item.get("citationId"):
                        citations.add(str(item["citationId"]))
                if isinstance(c[1], list):
                    walk_inlines(c[1])
            elif isinstance(c, list):
                for sub in c:
                    if isinstance(sub, list):
                        walk_inlines(sub)
                    elif isinstance(sub, dict):
                        walk_inlines([sub])

    def walk_blocks(blocks: list[Any]) -> None:
        nonlocal tables_count, code_blocks_count
        for blk in blocks:
            if not isinstance(blk, dict):
                continue
            t = blk.get("t")
            c = blk.get("c")
            if t == "Header" and isinstance(c, list) and len(c) >= 3:
                lvl = int(c[0])
                ident = c[1][0] if isinstance(c[1], list) and c[1] else ""
                txt = _stringify_inlines(c[2]) if isinstance(c[2], list) else ""
                headings.append({"level": lvl, "id": str(ident), "text": txt})
                if isinstance(c[2], list):
                    walk_inlines(c[2])
                plain_chunks.append("\n")
            elif t in ("Para", "Plain") and isinstance(c, list):
                walk_inlines(c)
                plain_chunks.append("\n")
            elif t == "CodeBlock" and isinstance(c, list) and len(c) >= 2:
                code_blocks_count += 1
                classes = c[0][1] if isinstance(c[0], list) and len(c[0]) >= 2 and isinstance(c[0][1], list) else []
                lang = str(classes[0]) if classes else "plain"
                code_languages[lang] = code_languages.get(lang, 0) + 1
                plain_chunks.append(str(c[1]) + "\n")
            elif t == "Table":
                tables_count += 1
            elif t in ("BulletList", "OrderedList") and isinstance(c, list):
                items = c[1] if (t == "OrderedList" and len(c) >= 2 and isinstance(c[1], list)) else c
                for item in items:
                    if isinstance(item, list):
                        walk_blocks(item)
            elif t == "BlockQuote" and isinstance(c, list):
                walk_blocks(c)
            elif t == "Div" and isinstance(c, list) and len(c) >= 2 and isinstance(c[1], list):
                walk_blocks(c[1])

    walk_blocks(ast_doc.get("blocks") or [])

    full_text = "".join(plain_chunks).strip()
    words = len(full_text.split()) if full_text else 0
    chars = len(full_text)
    ascii_c = sum(1 for ch in full_text if ord(ch) < 128)
    non_ascii_c = chars - ascii_c
    est_tokens = max(1, math.ceil(ascii_c / 3.8 + non_ascii_c / 1.5)) if chars > 0 else 0

    return {
        "metadata": meta,
        "headings": headings,
        "stats": {
            "words": words,
            "characters": chars,
            "estimated_tokens": est_tokens,
            "headings_count": len(headings),
            "links_count": len(links),
            "images_count": len(images),
            "citations_count": len(citations),
            "code_blocks_count": code_blocks_count,
            "math_expressions_count": math_count,
            "tables_count": tables_count,
        },
        "images": images,
        "links": links,
        "citations": sorted(citations),
        "code_languages": code_languages,
    }


def inspect_document(input_path: str | Path, from_fmt: str | None = None) -> dict[str, Any]:
    """Run real pandoc AST parsing on input_path and return structured digest."""
    exe = require_pandoc()
    p = Path(input_path).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    cmd = [exe, str(p), "-t", "json"]
    if from_fmt:
        cmd.extend(["-f", from_fmt])
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Pandoc AST parse failed: {proc.stderr.strip()}")

    ast_doc = json.loads(proc.stdout)
    digest = analyze_pandoc_ast(ast_doc, base_dir=p.parent)
    digest["file"] = str(p)
    return digest


def parse_bib_keys(bib_path: str | Path) -> set[str]:
    """Extract defined citation IDs from a BibTeX (.bib) or CSL-JSON (.json) file."""
    p = Path(bib_path).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"Bibliography file not found: {bib_path}")
    raw = p.read_text(encoding="utf-8", errors="replace")
    if p.suffix.lower() == ".json":
        data = json.loads(raw)
        if isinstance(data, list):
            return {str(item["id"]) for item in data if isinstance(item, dict) and "id" in item}
        return set()
    return set(BIB_ENTRY_RE.findall(raw))


def validate_digest(digest: dict[str, Any], known_bib_keys: set[str] | None = None) -> list[dict[str, Any]]:
    """Run deterministic pre-flight checks on an analyzed AST digest."""
    issues: list[dict[str, Any]] = []
    file_label = digest.get("file", "<document>")

    for img in digest.get("images", []):
        if not img.get("is_remote") and not img.get("exists_on_disk"):
            issues.append(
                {
                    "code": "MISSING_IMAGE",
                    "severity": "error",
                    "file": file_label,
                    "target": img["src"],
                    "message": f"Referenced local image '{img['src']}' does not exist on disk.",
                }
            )

    for lnk in digest.get("links", []):
        if not str(lnk.get("url") or "").strip():
            issues.append(
                {
                    "code": "EMPTY_LINK",
                    "severity": "warning",
                    "file": file_label,
                    "target": lnk.get("text", ""),
                    "message": f"Link '{lnk.get('text', '')}' has an empty target URL.",
                }
            )

    prev_lvl = 0
    for h in digest.get("headings", []):
        lvl = int(h["level"])
        if prev_lvl > 0 and lvl > prev_lvl + 1:
            issues.append(
                {
                    "code": "HEADING_LEVEL_SKIP",
                    "severity": "warning",
                    "file": file_label,
                    "target": h["text"],
                    "message": f"Heading '{h['text']}' jumps from H{prev_lvl} directly to H{lvl}.",
                }
            )
        prev_lvl = lvl

    if known_bib_keys is not None:
        for ckey in digest.get("citations", []):
            if ckey not in known_bib_keys:
                issues.append(
                    {
                        "code": "MISSING_CITATION",
                        "severity": "error",
                        "file": file_label,
                        "target": ckey,
                        "message": f"Citation '@{ckey}' is not defined in the bibliography.",
                    }
                )

    return issues


def doctor_document(
    input_path: str | Path,
    bib_path: str | Path | None = None,
    from_fmt: str | None = None,
) -> dict[str, Any]:
    """Inspect a document via Pandoc AST and verify local assets, headings, and citations."""
    digest = inspect_document(input_path, from_fmt=from_fmt)
    bib_keys = parse_bib_keys(bib_path) if bib_path else None
    issues = validate_digest(digest, known_bib_keys=bib_keys)
    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "ok": errors == 0,
        "file": digest["file"],
        "errors": errors,
        "warnings": warnings,
        "issues": issues,
        "stats": digest["stats"],
    }


def convert_document(
    inputs: list[str | Path],
    output_path: str | Path,
    from_fmt: str | None = None,
    to_fmt: str | None = None,
    standalone: bool = True,
    toc: bool = False,
    bib_path: str | Path | None = None,
    csl_path: str | Path | None = None,
    metadata: dict[str, str] | None = None,
    resource_paths: list[str | Path] | None = None,
) -> dict[str, Any]:
    """Convert one or more input files into output_path using the real Pandoc engine."""
    exe = require_pandoc()
    in_paths = [Path(x).resolve() for x in inputs]
    for p in in_paths:
        if not p.is_file():
            raise FileNotFoundError(f"Input file not found: {p}")

    out_p = Path(output_path).resolve()
    out_p.parent.mkdir(parents=True, exist_ok=True)

    cmd = [exe] + [str(p) for p in in_paths] + ["-o", str(out_p)]
    if from_fmt:
        cmd.extend(["-f", from_fmt])
    if to_fmt:
        cmd.extend(["-t", to_fmt])
    if standalone:
        cmd.append("--standalone")
    if toc:
        cmd.append("--toc")
    if bib_path:
        bib_p = Path(bib_path).resolve()
        if not bib_p.is_file():
            raise FileNotFoundError(f"Bibliography file not found: {bib_path}")
        cmd.extend(["--citeproc", "--bibliography", str(bib_p)])
    if csl_path:
        csl_p = Path(csl_path).resolve()
        if not csl_p.is_file():
            raise FileNotFoundError(f"CSL style file not found: {csl_path}")
        cmd.extend(["--csl", str(csl_p)])
    if metadata:
        for k, v in metadata.items():
            cmd.extend(["--metadata", f"{k}={v}"])
    if resource_paths:
        sep = ":" if ";" not in str(resource_paths[0]) else ";"
        joined = sep.join(str(Path(rp).resolve()) for rp in resource_paths)
        cmd.extend(["--resource-path", joined])

    t0 = time.perf_counter()
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    if proc.returncode != 0:
        raise RuntimeError(f"Pandoc conversion failed ({proc.returncode}): {proc.stderr.strip()}")
    if not out_p.is_file():
        raise RuntimeError(f"Pandoc exited 0 but output file was not created: {out_p}")

    raw_out = out_p.read_bytes()
    sha256 = hashlib.sha256(raw_out).hexdigest()

    return {
        "ok": True,
        "inputs": [str(p) for p in in_paths],
        "output": str(out_p),
        "format": to_fmt or out_p.suffix.lstrip("."),
        "size_bytes": len(raw_out),
        "sha256": sha256,
        "elapsed_ms": elapsed_ms,
        "warnings": [ln for ln in proc.stderr.splitlines() if ln.strip()],
    }
