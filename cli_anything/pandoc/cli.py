"""Agent-native CLI and interactive REPL for cli-anything-pandoc."""

from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .backend import convert_document, doctor_document, inspect_document, probe_backends
from .project import (
    add_chapter,
    build_project,
    create_project,
    doctor_project,
    load_project,
    project_summary,
    redo_project,
    remove_chapter,
    reorder_chapter,
    set_project_meta,
    undo_project,
)


def _emit(payload: dict[str, Any], as_json: bool, human_text: str) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(human_text)


def _parse_kv_pairs(items: list[str] | None) -> dict[str, str]:
    out: dict[str, str] = {}
    for item in items or []:
        if "=" not in item:
            raise ValueError(f"Expected KEY=VALUE metadata argument, got '{item}'")
        k, v = item.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", dest="sub_json", help="Emit deterministic JSON output.")

    parser = argparse.ArgumentParser(
        prog="cli-anything-pandoc",
        description="Agent-native CLI harness for Pandoc AST inspection, pre-flight validation, and stateful multi-chapter builds.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--json", action="store_true", dest="global_json", help="Emit deterministic JSON output.")

    sub = parser.add_subparsers(dest="command")

    # backends
    sub.add_parser("backends", parents=[common], help="Probe installed Pandoc engine, supported formats, and PDF engines.")

    # inspect
    p_insp = sub.add_parser("inspect", parents=[common], help="Parse document via Pandoc AST into structured outline, stats, assets, and citations.")
    p_insp.add_argument("input", help="Input document path (.md, .docx, .html, .tex, .rst, .epub).")
    p_insp.add_argument("-f", "--from", dest="from_fmt", default=None, help="Explicit Pandoc input format.")

    # doctor
    p_doc = sub.add_parser("doctor", parents=[common], help="Pre-flight check for missing images, undefined BibTeX citations, and heading skips.")
    p_doc.add_argument("input", help="Input document path or *.pandoc.json project file.")
    p_doc.add_argument("--bib", default=None, help="Optional BibTeX (.bib) or CSL-JSON (.json) bibliography file.")
    p_doc.add_argument("-f", "--from", dest="from_fmt", default=None, help="Explicit Pandoc input format.")

    # convert
    p_conv = sub.add_parser("convert", parents=[common], help="Convert one or more documents using the real Pandoc engine.")
    p_conv.add_argument("inputs", nargs="+", help="Input file path(s).")
    p_conv.add_argument("-o", "--output", required=True, help="Output file path (.docx, .html, .epub, .tex, .pptx, .md).")
    p_conv.add_argument("-f", "--from", dest="from_fmt", default=None, help="Explicit Pandoc input format.")
    p_conv.add_argument("-t", "--to", dest="to_fmt", default=None, help="Explicit Pandoc output format.")
    p_conv.add_argument("--no-standalone", action="store_true", help="Omit --standalone wrapper.")
    p_conv.add_argument("--toc", action="store_true", help="Include Table of Contents.")
    p_conv.add_argument("--bib", default=None, help="Bibliography file (.bib or .json) enabling --citeproc.")
    p_conv.add_argument("--csl", default=None, help="CSL citation style file.")
    p_conv.add_argument("-M", "--meta", action="append", default=[], help="Metadata KEY=VALUE (repeatable).")

    # project group
    p_proj = sub.add_parser("project", parents=[common], help="Manage stateful multi-chapter Pandoc workspaces with Undo/Redo.")
    proj_sub = p_proj.add_subparsers(dest="proj_cmd")

    pn = proj_sub.add_parser("new", parents=[common], help="Create a new stateful Pandoc project JSON.")
    pn.add_argument("-o", "--output", required=True, help="Output project JSON path (e.g. book.pandoc.json).")
    pn.add_argument("--title", required=True, help="Document or book title.")
    pn.add_argument("--author", default="", help="Author name.")
    pn.add_argument("--lang", default="en", help="BCP-47 language tag (default: en).")
    pn.add_argument("--bib", default=None, help="Optional bibliography path.")

    pi = proj_sub.add_parser("info", parents=[common], help="Show current project state, chapters, and undo/redo depth.")
    pi.add_argument("-p", "--project", required=True, help="Project JSON file path.")

    pa = proj_sub.add_parser("add-chapter", parents=[common], help="Add a chapter file to the project.")
    pa.add_argument("-p", "--project", required=True, help="Project JSON file path.")
    pa.add_argument("chapter", help="Chapter file path.")
    pa.add_argument("--position", type=int, default=None, help="0-based insertion index (default: append).")

    prm = proj_sub.add_parser("remove-chapter", parents=[common], help="Remove a chapter by 0-based index or filename.")
    prm.add_argument("-p", "--project", required=True, help="Project JSON file path.")
    prm.add_argument("target", help="Chapter 0-based index or path/filename.")

    pro = proj_sub.add_parser("reorder", parents=[common], help="Move a chapter from one 0-based index to another.")
    pro.add_argument("-p", "--project", required=True, help="Project JSON file path.")
    pro.add_argument("from_index", type=int, help="Current 0-based index.")
    pro.add_argument("to_index", type=int, help="Target 0-based index.")

    psm = proj_sub.add_parser("set-meta", parents=[common], help="Update project metadata key.")
    psm.add_argument("-p", "--project", required=True, help="Project JSON file path.")
    psm.add_argument("key", help="Metadata key (e.g. title, author, subtitle, bibliography).")
    psm.add_argument("value", help="Metadata value.")

    pu = proj_sub.add_parser("undo", parents=[common], help="Undo last project mutation.")
    pu.add_argument("-p", "--project", required=True, help="Project JSON file path.")

    prd = proj_sub.add_parser("redo", parents=[common], help="Redo previously undone project mutation.")
    prd.add_argument("-p", "--project", required=True, help="Project JSON file path.")

    pdoc = proj_sub.add_parser("doctor", parents=[common], help="Validate all project chapters, images, and bibliography citations.")
    pdoc.add_argument("-p", "--project", required=True, help="Project JSON file path.")

    pb = proj_sub.add_parser("build", parents=[common], help="Compile all project chapters into an output artifact via Pandoc.")
    pb.add_argument("-p", "--project", required=True, help="Project JSON file path.")
    pb.add_argument("-o", "--output", required=True, help="Output artifact path (.docx, .epub, .html, .tex, .pptx).")
    pb.add_argument("-t", "--to", dest="to_fmt", default=None, help="Explicit Pandoc target format.")
    pb.add_argument("--no-toc", action="store_true", help="Disable Table of Contents.")

    # repl
    p_repl = sub.add_parser("repl", help="Launch interactive stateful REPL session.")
    p_repl.add_argument("-p", "--project", default=None, help="Optional default project JSON path.")

    return parser


def run_repl(default_project: str | None = None) -> int:
    active_proj = default_project
    print(f"cli-anything-pandoc v{__version__} interactive REPL (type 'help' or 'exit')")
    while True:
        label = Path(active_proj).stem if active_proj else "pandoc"
        try:
            raw = input(f"{label}> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not raw:
            continue
        if raw in ("exit", "quit"):
            break
        if raw.startswith("use "):
            active_proj = raw.split(" ", 1)[1].strip()
            print(f"Active project set to: {active_proj}")
            continue
        tokens = shlex.split(raw)
        if active_proj and tokens and tokens[0] == "project" and len(tokens) >= 2 and tokens[1] != "new":
            if "-p" not in tokens and "--project" not in tokens:
                tokens.extend(["--project", active_proj])
        main(tokens)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    as_json = bool(getattr(args, "global_json", False) or getattr(args, "sub_json", False))

    if args.command is None:
        parser.print_help()
        return 0

    if args.command == "repl":
        return run_repl(default_project=args.project)

    try:
        if args.command == "backends":
            info = probe_backends()
            human = (
                f"Pandoc Available : {info['pandoc_available']} ({info['pandoc_path'] or 'not found'})\n"
                f"Version          : {info['version'] or 'N/A'}\n"
                f"Formats          : {info['input_formats_count']} inputs / {info['output_formats_count']} outputs\n"
                f"PDF Engines      : {', '.join(info['pdf_engines']) or 'None detected'}"
            )
            _emit(info, as_json, human)
            return 0 if info["pandoc_available"] else 1

        if args.command == "inspect":
            digest = inspect_document(args.input, from_fmt=args.from_fmt)
            st = digest["stats"]
            human_lines = [
                f"File     : {digest['file']}",
                f"Stats    : {st['words']} words | ~{st['estimated_tokens']} tokens | "
                f"{st['headings_count']} headings | {st['images_count']} images | "
                f"{st['citations_count']} citations | {st['tables_count']} tables",
            ]
            if digest["headings"]:
                human_lines.append("Outline  :")
                for h in digest["headings"]:
                    indent = "  " * int(h["level"])
                    human_lines.append(f"{indent}H{h['level']} {h['text']}")
            _emit(digest, as_json, "\n".join(human_lines))
            return 0

        if args.command == "doctor":
            inp = Path(args.input)
            if inp.name.endswith(".pandoc.json"):
                res = doctor_project(inp)
            else:
                res = doctor_document(inp, bib_path=args.bib, from_fmt=args.from_fmt)
            status = "PASS" if res["ok"] else "FAIL"
            human_lines = [f"[{status}] errors={res['errors']} warnings={res['warnings']}"]
            for iss in res["issues"]:
                human_lines.append(f"  - [{iss['severity'].upper()}] {iss['code']}: {iss['message']}")
            _emit(res, as_json, "\n".join(human_lines))
            return 0 if res["ok"] else 1

        if args.command == "convert":
            meta = _parse_kv_pairs(args.meta)
            res = convert_document(
                inputs=args.inputs,
                output_path=args.output,
                from_fmt=args.from_fmt,
                to_fmt=args.to_fmt,
                standalone=not args.no_standalone,
                toc=args.toc,
                bib_path=args.bib,
                csl_path=args.csl,
                metadata=meta,
            )
            human = (
                f"Converted -> {res['output']} ({res['size_bytes']:,} bytes, "
                f"sha256={res['sha256'][:12]}..., {res['elapsed_ms']}ms)"
            )
            _emit(res, as_json, human)
            return 0

        if args.command == "project":
            pc = args.proj_cmd
            if not pc:
                parser.parse_args(["project", "--help"])
                return 0
            if pc == "new":
                res = create_project(args.output, title=args.title, author=args.author, lang=args.lang, bibliography=args.bib)
                _emit(res, as_json, f"Created project: {res['project_file']} ('{args.title}')")
                return 0
            if pc == "info":
                p = Path(args.project).resolve()
                summ = project_summary(load_project(p), p)
                human = (
                    f"Project  : {summ['title']} ({summ['project_file']})\n"
                    f"Chapters : {summ['chapters_count']} ({', '.join(summ['chapters']) or 'none'})\n"
                    f"History  : undo={summ['undo_depth']} | redo={summ['redo_depth']}"
                )
                _emit(summ, as_json, human)
                return 0
            if pc == "add-chapter":
                res = add_chapter(args.project, args.chapter, position=args.position)
                _emit(res, as_json, f"Added chapter: {res['added']} (total={res['project']['chapters_count']})")
                return 0
            if pc == "remove-chapter":
                res = remove_chapter(args.project, args.target)
                _emit(res, as_json, f"Removed chapter: {res['removed']}")
                return 0
            if pc == "reorder":
                res = reorder_chapter(args.project, args.from_index, args.to_index)
                _emit(res, as_json, f"Moved '{res['moved']}' from {res['from']} to {res['to']}")
                return 0
            if pc == "set-meta":
                res = set_project_meta(args.project, args.key, args.value)
                _emit(res, as_json, f"Updated {args.key} = {args.value}")
                return 0
            if pc == "undo":
                res = undo_project(args.project)
                _emit(res, as_json, "Undo complete." if res["ok"] else str(res.get("reason")))
                return 0 if res["ok"] else 1
            if pc == "redo":
                res = redo_project(args.project)
                _emit(res, as_json, "Redo complete." if res["ok"] else str(res.get("reason")))
                return 0 if res["ok"] else 1
            if pc == "doctor":
                res = doctor_project(args.project)
                status = "PASS" if res["ok"] else "FAIL"
                _emit(res, as_json, f"[Project {status}] chapters={res['chapters_checked']} errors={res['errors']} warnings={res['warnings']}")
                return 0 if res["ok"] else 1
            if pc == "build":
                res = build_project(args.project, args.output, to_fmt=args.to_fmt, toc=not args.no_toc)
                _emit(res, as_json, f"Built {res['chapters_built']} chapter(s) -> {res['output']} ({res['size_bytes']:,} bytes)")
                return 0

    except Exception as exc:
        if as_json:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 2

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
