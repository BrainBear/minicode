import json
from typing import Any

from agent_types import ToolOutcome

# ── 截断规则 ──────────────────────────────────────────────

MAX_LIST_ITEMS = 50
MAX_STRING_CHARS = 3000
MAX_OBSERVATION_CHARS = 4000


def _truncate_field(key: str, value: Any) -> tuple[Any, bool]:
    """按类型截断单个字段，返回 (截断后的值, 是否被截断)。"""
    if isinstance(value, list) and len(value) > MAX_LIST_ITEMS:
        return value[:MAX_LIST_ITEMS], True
    if isinstance(value, str) and len(value) > MAX_STRING_CHARS:
        return value[:MAX_STRING_CHARS], True
    return value, False


def project_observation(outcome: ToolOutcome) -> ToolOutcome:
    """保留 data 中所有字段，按类型截断。"""
    projected: ToolOutcome = {
        "ok": outcome["ok"],
        "tool": outcome["tool"],
        "summary": outcome["summary"],
    }

    if not outcome.get("ok"):
        projected["error"] = outcome.get("error", "unknown_error")

    data = outcome.get("data", {})
    if isinstance(data, dict):
        truncated_data = {}
        any_truncated = False
        for k, v in data.items():
            truncated_v, was_truncated = _truncate_field(k, v)
            truncated_data[k] = truncated_v
            if was_truncated:
                any_truncated = True
        projected["data"] = truncated_data
        if any_truncated:
            projected["truncated"] = True
    else:
        projected["data"] = data

    return projected


def format_observation(outcome: ToolOutcome) -> str:
    """序列化为 JSON 字符串，超限时逐步降级。"""
    projected = project_observation(outcome)
    serialized = json.dumps(projected, ensure_ascii=False)

    if len(serialized) <= MAX_OBSERVATION_CHARS:
        return serialized

    fallback: dict[str, Any] = {
        "ok": projected.get("ok"),
        "tool": projected.get("tool"),
        "summary": str(projected.get("summary", ""))[:200],
        "truncated": True,
    }
    if not projected.get("ok"):
        fallback["error"] = projected.get("error")

    return json.dumps(fallback, ensure_ascii=False)[:MAX_OBSERVATION_CHARS]
