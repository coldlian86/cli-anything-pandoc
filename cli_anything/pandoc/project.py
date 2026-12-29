"""Stateful multi-chapter Pandoc project workspace with Undo/Redo history."""

from __future__ import annotations

import copy
import datetime
import json
from pathlib import Path
from typing import Any

from .backend import convert_document, inspect_document, parse_bib_keys, validate_digest

MAX_HISTORY = 30


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def _snapshot_core(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": data.get("title", ""),
        "author": data.get("author", ""),
        "lang": data.get("lang", "en"),
        "bibliography": data.get("bibliography"),
        "csl": data.get("csl"),
        "metadata": copy.deepcopy(data.get("metadata") or {}),
        "chapters": copy.deepcopy(data.get("chapters") or []),
    }


def _apply_snapshot(data: dict[str, Any], snap: dict[str, Any]) -> None:
    for k, v in snap.items():
        data[k] = copy.deepcopy(v)


def load_project(project_path: str | Path) -> dict[str, Any]:
    p = Path(project_path).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"Project file not found: {project_path}")
    return json.loads(p.read_text(encoding="utf-8"))


def save_project(project_path: str | Path, data: dict[str, Any]) -> Path:
    p = Path(project_path).resolve()
    p.parent.mkdir(parents=True, exist_ok=True)
    data["updated_at"] = _now_iso()
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return p


def _push_undo(data: dict[str, Any]) -> None:
    hist = data.setdefault("history", [])
    hist.append(_snapshot_core(data))
    if len(hist) > MAX_HISTORY:
        del hist[:-MAX_HISTORY]
    data["redo_stack"] = []


def create_project(
    project_path: str | Path,
    title: str,
    author: str = "",
    lang: str = "en",
    bibliography: str | None = None,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "schema": "cli-anything-pandoc/v1",
        "title": title,
        "author": author,
        "lang": lang,
        "bibliography": bibliography,
        "csl": None,
        "metadata": {"title": title, **({"author": author} if author else {}), "lang": lang},
        "chapters": [],
        "history": [],
        "redo_stack": [],
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
    }
    saved = save_project(project_path, data)
    return {"ok": True, "project_file": str(saved), "project": project_summary(data, saved)}


def project_summary(data: dict[str, Any], project_file: Path) -> dict[str, Any]:
    return {
        "project_file": str(project_file),
        "title": data.get("title"),
        "author": data.get("author"),
        "lang": data.get("lang"),
        "bibliography": data.get("bibliography"),
        "chapters_count": len(data.get("chapters") or []),
        "chapters": data.get("chapters") or [],
        "metadata": data.get("metadata") or {},
        "undo_depth": len(data.get("history") or []),
        "redo_depth": len(data.get("redo_stack") or []),
        "updated_at": data.get("updated_at"),
    }


def add_chapter(
    project_path: str | Path,
    chapter_file: str,
    position: int | None = None,
) -> dict[str, Any]:
    proj_p = Path(project_path).resolve()
    data = load_project(proj_p)
    cand = Path(chapter_file)
    resolved = cand.resolve() if cand.is_absolute() else (proj_p.parent / cand).resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"Chapter file not found: {chapter_file}")

    try:
        stored_path = resolved.relative_to(proj_p.parent).as_posix()
    except ValueError:
        stored_path = str(resolved)

    _push_undo(data)
    chapters: list[str] = data.setdefault("chapters", [])
    if position is None or position >= len(chapters):
        chapters.append(stored_path)
    else:
        chapters.insert(max(0, position), stored_path)

    save_project(proj_p, data)
    return {"ok": True, "added": stored_path, "project": project_summary(data, proj_p)}


def remove_chapter(project_path: str | Path, target: str) -> dict[str, Any]:
    proj_p = Path(project_path).resolve()
    data = load_project(proj_p)
    chapters: list[str] = data.get("chapters") or []

    idx: int | None = None
    if target.isdigit():
        i = int(target)
        if 0 <= i < len(chapters):
            idx = i
    if idx is None:
        for i, ch in enumerate(chapters):
            if ch == target or Path(ch).name == target:
                idx = i
                break
    if idx is None:
        raise ValueError(f"Chapter '{target}' not found in project.")

    _push_undo(data)
    removed = chapters.pop(idx)
    save_project(proj_p, data)
    return {"ok": True, "removed": removed, "project": project_summary(data, proj_p)}


def reorder_chapter(project_path: str | Path, from_idx: int, to_idx: int) -> dict[str, Any]:
    proj_p = Path(project_path).resolve()
    data = load_project(proj_p)
    chapters: list[str] = data.get("chapters") or []
    if not (0 <= from_idx < len(chapters)) or not (0 <= to_idx < len(chapters)):
        raise IndexError(f"Chapter index out of range (0..{max(0, len(chapters) - 1)}).")

    _push_undo(data)
    item = chapters.pop(from_idx)
    chapters.insert(to_idx, item)
    save_project(proj_p, data)
    return {"ok": True, "moved": item, "from": from_idx, "to": to_idx, "project": project_summary(data, proj_p)}


def set_project_meta(project_path: str | Path, key: str, value: str) -> dict[str, Any]:
    proj_p = Path(project_path).resolve()
    data = load_project(proj_p)
    _push_undo(data)
    if key in ("title", "author", "lang", "bibliography", "csl"):
        data[key] = value
    if key in ("title", "author", "lang") or key not in ("bibliography", "csl"):
        data.setdefault("metadata", {})[key] = value
    save_project(proj_p, data)
    return {"ok": True, "key": key, "value": value, "project": project_summary(data, proj_p)}


def undo_project(project_path: str | Path) -> dict[str, Any]:
    proj_p = Path(project_path).resolve()
    data = load_project(proj_p)
    hist = data.get("history") or []
    if not hist:
        return {"ok": False, "reason": "Nothing to undo.", "project": project_summary(data, proj_p)}

    data.setdefault("redo_stack", []).append(_snapshot_core(data))
    prev = hist.pop()
    _apply_snapshot(data, prev)
    save_project(proj_p, data)
    return {"ok": True, "action": "undo", "project": project_summary(data, proj_p)}


def redo_project(project_path: str | Path) -> dict[str, Any]:
    proj_p = Path(project_path).resolve()
    data = load_project(proj_p)
    redo_s = data.get("redo_stack") or []
    if not redo_s:
        return {"ok": False, "reason": "Nothing to redo.", "project": project_summary(data, proj_p)}

    data.setdefault("history", []).append(_snapshot_core(data))
    nxt = redo_s.pop()
    _apply_snapshot(data, nxt)
    save_project(proj_p, data)
    return {"ok": True, "action": "redo", "project": project_summary(data, proj_p)}


def _resolve_proj_file(proj_p: Path, rel_or_abs: str) -> Path:
    cand = Path(rel_or_abs)
    return cand if cand.is_absolute() else (proj_p.parent / cand).resolve()


def doctor_project(project_path: str | Path) -> dict[str, Any]:
    proj_p = Path(project_path).resolve()
    data = load_project(proj_p)
    chapters = data.get("chapters") or []
    bib_cfg = data.get("bibliography")
    bib_keys: set[str] | None = None
    issues: list[dict[str, Any]] = []

    if bib_cfg:
        bib_p = _resolve_proj_file(proj_p, bib_cfg)
        if not bib_p.is_file():
            issues.append(
                {
                    "code": "MISSING_BIBLIOGRAPHY",
                    "severity": "error",
                    "file": str(proj_p),
                    "target": bib_cfg,
                    "message": f"Configured bibliography '{bib_cfg}' does not exist.",
                }
            )
        else:
            bib_keys = parse_bib_keys(bib_p)

    total_words = 0
    total_tokens = 0
    for ch in chapters:
        ch_p = _resolve_proj_file(proj_p, ch)
        if not ch_p.is_file():
            issues.append(
                {
                    "code": "MISSING_CHAPTER",
                    "severity": "error",
                    "file": str(proj_p),
                    "target": ch,
                    "message": f"Chapter file '{ch}' does not exist.",
                }
            )
            continue
        digest = inspect_document(ch_p)
        total_words += digest["stats"]["words"]
        total_tokens += digest["stats"]["estimated_tokens"]
        issues.extend(validate_digest(digest, known_bib_keys=bib_keys))

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    return {
        "ok": errors == 0,
        "project_file": str(proj_p),
        "chapters_checked": len(chapters),
        "total_words": total_words,
        "total_estimated_tokens": total_tokens,
        "errors": errors,
        "warnings": warnings,
        "issues": issues,
    }


def build_project(
    project_path: str | Path,
    output_path: str | Path,
    to_fmt: str | None = None,
    toc: bool = True,
) -> dict[str, Any]:
    proj_p = Path(project_path).resolve()
    data = load_project(proj_p)
    chapters = data.get("chapters") or []
    if not chapters:
        raise ValueError("Project has 0 chapters. Add at least one chapter before building.")

    in_files = [_resolve_proj_file(proj_p, ch) for ch in chapters]
    resource_dirs = sorted({p.parent for p in in_files} | {proj_p.parent})
    bib_p = _resolve_proj_file(proj_p, data["bibliography"]) if data.get("bibliography") else None
    csl_p = _resolve_proj_file(proj_p, data["csl"]) if data.get("csl") else None
    meta = {str(k): str(v) for k, v in (data.get("metadata") or {}).items() if v is not None and str(v) != ""}

    res = convert_document(
        inputs=in_files,
        output_path=output_path,
        to_fmt=to_fmt,
        standalone=True,
        toc=toc,
        bib_path=bib_p,
        csl_path=csl_p,
        metadata=meta,
        resource_paths=list(resource_dirs),
    )
    res["project_file"] = str(proj_p)
    res["chapters_built"] = len(in_files)
    return res
