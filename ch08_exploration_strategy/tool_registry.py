import json
from collections.abc import Callable
from typing import Any

from agent_types import Tool, ToolOutcome
from explore_tools import LIST_FILES, SEARCH_TEXT, READ_FILE


# ── 注册表 ────────────────────────────────────────────────
# 新增工具类别时：加一行导入 + 注册到 ALL_TOOLS。

ALL_TOOLS: list[Tool] = [LIST_FILES, SEARCH_TEXT, READ_FILE]

# OpenAI API 需要的 tools 格式（从 Tool 实例自动派生）
TOOLS: list[dict[str, Any]] = [t.schema for t in ALL_TOOLS]

# 工具名 → handler 的映射
_TOOL_HANDLERS: dict[str, Callable[[dict[str, Any]], ToolOutcome]] = {
    t.name: t.handler for t in ALL_TOOLS
}


def run_tool(tool_name: str, arguments_text: str) -> ToolOutcome:
    """解析 JSON 参数并分发到对应工具的 handler。"""
    try:
        arguments = json.loads(arguments_text) if arguments_text else {}
    except json.JSONDecodeError:
        return {
            "ok": False,
            "tool": tool_name,
            "error": "json_decode_error",
            "summary": f"工具参数解析失败：{arguments_text}",
            "data": {"raw_arguments": arguments_text},
        }

    if not isinstance(arguments, dict):
        return {
            "ok": False,
            "tool": tool_name,
            "error": "invalid_arguments",
            "summary": "工具参数必须是 JSON 对象。",
            "data": {},
        }

    handler = _TOOL_HANDLERS.get(tool_name)
    if handler is None:
        return {
            "ok": False,
            "tool": tool_name,
            "error": "unknown_tool",
            "summary": f"未知工具：{tool_name}",
            "data": {},
        }

    if tool_name == "read_file" and not str(arguments.get("path", "")).strip():
        return {
            "ok": False,
            "tool": tool_name,
            "error": "invalid_arguments",
            "summary": "参数错误：缺少 path。",
            "data": {},
        }

    return handler(arguments)
