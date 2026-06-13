import json
from collections.abc import Callable
from typing import Any

from agent_types import Tool, ToolOutcome
from explore_tools import LIST_FILES, SEARCH_TEXT, READ_FILE
from edit_tools import REPLACE_TEXT
from human_loop import ASK_USER
from task_plan import SUBMIT_PLAN, MARK_STEP_DONE


# ── 注册表 ────────────────────────────────────────────────

ALL_TOOLS: list[Tool] = [
    LIST_FILES, SEARCH_TEXT, READ_FILE, REPLACE_TEXT, ASK_USER,
    SUBMIT_PLAN, MARK_STEP_DONE,
]

TOOLS: list[dict[str, Any]] = [t.schema for t in ALL_TOOLS]

_TOOL_HANDLERS: dict[str, Callable[[dict[str, Any]], ToolOutcome]] = {
    t.name: t.handler for t in ALL_TOOLS
}


def parse_tool_arguments(
    tool_name: str, arguments_text: str,
) -> tuple[dict[str, Any] | None, ToolOutcome | None]:
    try:
        arguments = json.loads(arguments_text) if arguments_text else {}
    except json.JSONDecodeError:
        return None, {
            "ok": False, "tool": tool_name, "error": "json_decode_error",
            "summary": f"工具参数解析失败：{arguments_text}",
            "data": {"raw_arguments": arguments_text},
        }

    if not isinstance(arguments, dict):
        return None, {
            "ok": False, "tool": tool_name, "error": "invalid_arguments",
            "summary": "工具参数必须是 JSON 对象。",
            "data": {},
        }

    return arguments, None


def run_tool(tool_name: str, arguments_text: str) -> ToolOutcome:
    """解析 JSON 参数并分发到对应工具的 handler。ask_user/submit_plan/mark_step_done 由 agent_loop 处理。"""
    arguments, error_outcome = parse_tool_arguments(tool_name, arguments_text)
    if error_outcome is not None:
        return error_outcome

    assert arguments is not None

    if tool_name == "ask_user":
        return {
            "ok": False, "tool": "ask_user", "error": "requires_human_input",
            "summary": "ask_user 须由 agent_loop 收集用户回复后生成 observation。",
            "data": {},
        }

    handler = _TOOL_HANDLERS.get(tool_name)
    if handler is None:
        return {
            "ok": False, "tool": tool_name, "error": "unknown_tool",
            "summary": f"未知工具：{tool_name}",
            "data": {},
        }

    return handler(arguments)
