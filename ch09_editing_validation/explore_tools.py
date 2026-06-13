import os
from pathlib import Path
from typing import Any, Literal

from agent_types import Tool, ToolOutcome

# ── 路径沙箱 ──────────────────────────────────────────────

REPO_ROOT = Path(__file__).resolve().parent

SKIP_DIR_NAMES = {".git", ".venv", "__pycache__", "node_modules", ".cursor"}
MAX_SEARCH_FILE_BYTES = 200_000
MAX_READ_LINES_DEFAULT = 80
MAX_READ_LINES_LIMIT = 200


def resolve_repo_path(rel_path: str) -> Path:
    rel = (rel_path or ".").strip()
    root = REPO_ROOT.resolve()
    target = (root / rel).resolve()

    if target != root and root not in target.parents:
        raise ValueError(f"路径超出仓库范围：{rel_path}")

    return target


# ── 内部工具函数 ──────────────────────────────────────────


def _outcome(
    *,
    ok: bool,
    tool: str,
    summary: str,
    data: dict[str, Any],
    error: str | None = None,
) -> ToolOutcome:
    result: ToolOutcome = {
        "ok": ok,
        "tool": tool,
        "summary": summary,
        "data": data,
    }
    if error is not None:
        result["error"] = error
    return result


def _should_skip_dir(name: str) -> bool:
    return name in SKIP_DIR_NAMES or name.startswith(".")


def _iter_search_files(root: Path) -> list[Path]:
    files: list[Path] = []

    if root.is_file():
        return [root]

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if not _should_skip_dir(name)]
        for filename in filenames:
            if filename.startswith("."):
                continue
            files.append(Path(dirpath) / filename)

    return files


# ── 工具实现 ──────────────────────────────────────────────


def _run_list_files(path: str) -> ToolOutcome:
    tool = "list_files"

    try:
        target = resolve_repo_path(path)
    except ValueError as exc:
        return _outcome(
            ok=False, tool=tool, error="path_escape",
            summary=str(exc), data={"path": path},
        )

    if not target.exists():
        return _outcome(
            ok=False, tool=tool, error="path_not_found",
            summary=f"路径不存在：{path}", data={"path": path},
        )

    if not target.is_dir():
        return _outcome(
            ok=False, tool=tool, error="not_a_directory",
            summary=f"不是目录：{path}", data={"path": path},
        )

    entries: list[dict[str, str]] = []
    for child in sorted(target.iterdir(), key=lambda item: item.name):
        if _should_skip_dir(child.name):
            continue
        entry_type: Literal["file", "dir"] = "dir" if child.is_dir() else "file"
        entries.append({"name": child.name, "type": entry_type})

    rel = str(target.relative_to(REPO_ROOT.resolve())) or "."
    return _outcome(
        ok=True, tool=tool,
        summary=f"列出目录 {rel}，共 {len(entries)} 项",
        data={"path": rel, "entries": entries},
    )


def _run_search_text(query: str, path: str) -> ToolOutcome:
    tool = "search_text"
    normalized_query = query.strip()

    if not normalized_query:
        return _outcome(
            ok=False, tool=tool, error="invalid_arguments",
            summary="参数错误：缺少 query。",
            data={"query": query, "path": path},
        )

    try:
        target = resolve_repo_path(path)
    except ValueError as exc:
        return _outcome(
            ok=False, tool=tool, error="path_escape",
            summary=str(exc),
            data={"query": normalized_query, "path": path},
        )

    if not target.exists():
        return _outcome(
            ok=False, tool=tool, error="path_not_found",
            summary=f"路径不存在：{path}",
            data={"query": normalized_query, "path": path},
        )

    matches: list[dict[str, Any]] = []
    search_root = target

    for file_path in _iter_search_files(search_root):
        if not file_path.is_file():
            continue
        if file_path.stat().st_size > MAX_SEARCH_FILE_BYTES:
            continue

        try:
            text = file_path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        rel_file = str(file_path.relative_to(REPO_ROOT.resolve()))
        for line_number, line in enumerate(text.splitlines(), start=1):
            if normalized_query not in line:
                continue
            matches.append(
                {"path": rel_file, "line": line_number, "snippet": line.strip()}
            )

    rel = str(search_root.relative_to(REPO_ROOT.resolve()))
    return _outcome(
        ok=True, tool=tool,
        summary=f"在 {rel} 下搜索「{normalized_query}」，命中 {len(matches)} 处",
        data={"query": normalized_query, "path": rel, "matches": matches},
    )


def _run_read_file(path: str, start_line: int, max_lines: int) -> ToolOutcome:
    tool = "read_file"

    if start_line < 1:
        start_line = 1

    max_lines = min(max(int(max_lines), 1), MAX_READ_LINES_LIMIT)

    try:
        target = resolve_repo_path(path)
    except ValueError as exc:
        return _outcome(
            ok=False, tool=tool, error="path_escape",
            summary=str(exc),
            data={"path": path, "start_line": start_line},
        )

    if not target.exists():
        return _outcome(
            ok=False, tool=tool, error="path_not_found",
            summary=f"文件不存在：{path}",
            data={"path": path, "start_line": start_line},
        )

    if not target.is_file():
        return _outcome(
            ok=False, tool=tool, error="not_a_file",
            summary=f"不是文件：{path}",
            data={"path": path, "start_line": start_line},
        )

    try:
        lines = target.read_text(encoding="utf-8").splitlines()
    except (UnicodeDecodeError, OSError) as exc:
        return _outcome(
            ok=False, tool=tool, error="read_failed",
            summary=f"无法读取文件：{exc}",
            data={"path": path, "start_line": start_line},
        )

    rel = str(target.relative_to(REPO_ROOT.resolve()))
    slice_start = start_line - 1
    selected = lines[slice_start : slice_start + max_lines]
    content = "\n".join(selected)
    end_line = start_line + len(selected) - 1 if selected else start_line

    return _outcome(
        ok=True, tool=tool,
        summary=f"读取 {rel} 第 {start_line}-{end_line} 行，共 {len(selected)} 行",
        data={
            "path": rel, "start_line": start_line, "end_line": end_line,
            "content": content, "total_lines": len(lines),
        },
    )


# ── Tool 实例 ─────────────────────────────────────────────

LIST_FILES = Tool(
    name="list_files",
    description="List files and directories under a repo-relative path.",
    parameters={
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Repo-relative directory path, default is .",
            }
        },
        "additionalProperties": False,
    },
    handler=lambda args: _run_list_files(
        str(args.get("path", ".")).strip() or "."
    ),
)

SEARCH_TEXT = Tool(
    name="search_text",
    description="Search for a text query in files under a repo-relative path.",
    parameters={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Text to search for, such as a function name.",
            },
            "path": {
                "type": "string",
                "description": "Repo-relative file or directory to search in.",
            },
        },
        "required": ["query"],
        "additionalProperties": False,
    },
    handler=lambda args: _run_search_text(
        str(args.get("query", "")).strip(),
        str(args.get("path", ".")).strip() or ".",
    ),
)

READ_FILE = Tool(
    name="read_file",
    description="Read a slice of a repo-relative text file.",
    parameters={
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Repo-relative file path.",
            },
            "start_line": {
                "type": "integer",
                "description": "1-based start line, default 1.",
            },
            "max_lines": {
                "type": "integer",
                "description": "Maximum lines to read, default 80.",
            },
        },
        "required": ["path"],
        "additionalProperties": False,
    },
    handler=lambda args: _run_read_file(
        str(args.get("path", "")).strip(),
        start_line=int(args.get("start_line", 1)),
        max_lines=int(args.get("max_lines", 80)),
    ),
)
