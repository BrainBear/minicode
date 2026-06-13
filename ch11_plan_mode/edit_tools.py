from typing import Any

from agent_types import Tool, ToolOutcome
from explore_tools import REPO_ROOT, resolve_repo_path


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


# ── 工具实现 ──────────────────────────────────────────────


def _run_replace_text(path: str, old_text: str, new_text: str) -> ToolOutcome:
    tool = "replace_text"

    if not old_text:
        return _outcome(
            ok=False, tool=tool, error="invalid_arguments",
            summary="参数错误：old_text 不能为空。",
            data={"path": path},
        )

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
            summary=f"文件不存在：{path}", data={"path": path},
        )

    if not target.is_file():
        return _outcome(
            ok=False, tool=tool, error="not_a_file",
            summary=f"不是文件：{path}", data={"path": path},
        )

    try:
        content = target.read_text(encoding="utf-8")
    except OSError as exc:
        return _outcome(
            ok=False, tool=tool, error="read_failed",
            summary=f"无法读取文件：{exc}", data={"path": path},
        )

    occurrences = content.count(old_text)
    rel = str(target.relative_to(REPO_ROOT.resolve()))

    if occurrences == 0:
        return _outcome(
            ok=False, tool=tool, error="text_not_found",
            summary=f"未找到要替换的文本：{path}",
            data={"path": rel},
        )

    if occurrences > 1:
        return _outcome(
            ok=False, tool=tool, error="ambiguous_match",
            summary=f"匹配到 {occurrences} 处，拒绝替换：{path}",
            data={"path": rel, "occurrences": occurrences},
        )

    updated = content.replace(old_text, new_text, 1)

    try:
        target.write_text(updated, encoding="utf-8")
    except OSError as exc:
        return _outcome(
            ok=False, tool=tool, error="write_failed",
            summary=f"写入失败：{exc}", data={"path": rel},
        )

    preview_line = ""
    for line in updated.splitlines():
        if new_text in line:
            preview_line = line.strip()
            break

    return _outcome(
        ok=True, tool=tool,
        summary=f"已在 {rel} 完成 1 处替换",
        data={
            "path": rel, "replaced_count": 1,
            "old_length": len(old_text), "new_length": len(new_text),
            "preview": preview_line,
        },
    )


# ── Tool 实例 ─────────────────────────────────────────────

REPLACE_TEXT = Tool(
    name="replace_text",
    description=(
        "Replace exactly one occurrence of old_text with new_text in a repo-relative file. "
        "old_text must match the file content exactly. Read the file first; do not rewrite entire files."
    ),
    parameters={
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Repo-relative file path to edit.",
            },
            "old_text": {
                "type": "string",
                "description": "Exact text to find once in the file.",
            },
            "new_text": {
                "type": "string",
                "description": "Replacement text.",
            },
        },
        "required": ["path", "old_text", "new_text"],
        "additionalProperties": False,
    },
    handler=lambda args: _run_replace_text(
        str(args.get("path", "")).strip(),
        str(args.get("old_text", "")),
        str(args.get("new_text", "")),
    ),
)
