from pathlib import PurePosixPath

from agent_types import ToolOutcome


def normalize_repo_path(path: str | None) -> str:
    if not path:
        return ""
    return str(PurePosixPath(path))


def set_pending_after_edit(
    outcome: ToolOutcome, pending: set[str],
    edit_tools: set[str] = frozenset({"replace_text"}),
) -> None:
    """编辑成功时，将路径加入待验证集合。"""
    if outcome.get("tool") not in edit_tools or not outcome.get("ok"):
        return

    data = outcome.get("data", {})
    if not isinstance(data, dict):
        return

    path = normalize_repo_path(str(data.get("path", "")))
    if path:
        pending.add(path)


def clear_pending_after_read(
    tool_name: str,
    outcome: ToolOutcome,
    pending: set[str],
) -> None:
    """read_file 成功时，从待验证集合中移除对应路径。"""
    if not pending or tool_name != "read_file" or not outcome.get("ok"):
        return

    data = outcome.get("data", {})
    if not isinstance(data, dict):
        return

    read_path = normalize_repo_path(str(data.get("path", "")))
    pending.discard(read_path)


def validation_nudge_user_message(paths: set[str]) -> str:
    path_list = "、".join(sorted(paths))
    return (
        f"[validation] 你刚编辑了 {path_list}，在给出最终回答之前，"
        f"必须先对每个文件调用 read_file，确认修改已写入磁盘。"
    )
