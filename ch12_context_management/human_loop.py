from typing import Any

from agent_types import Tool, ToolOutcome


# ── 工具实现 ──────────────────────────────────────────────


def validate_ask_user_arguments(arguments: dict[str, Any]) -> ToolOutcome | None:
    question = str(arguments.get("question", "")).strip()
    if question:
        return None

    return {
        "ok": False,
        "tool": "ask_user",
        "error": "invalid_arguments",
        "summary": "参数错误：question 不能为空。",
        "data": {},
    }


def build_ask_user_outcome(
    *,
    question: str,
    context: str,
    user_reply: str,
) -> ToolOutcome:
    normalized_question = question.strip()
    normalized_context = context.strip()
    normalized_reply = user_reply.strip()

    data: dict[str, Any] = {
        "question": normalized_question,
        "user_reply": normalized_reply,
        "status": "answered",
    }
    if normalized_context:
        data["context"] = normalized_context

    preview = normalized_reply if len(normalized_reply) <= 120 else normalized_reply[:120] + "..."
    return {
        "ok": True,
        "tool": "ask_user",
        "summary": f"用户已回复：{preview}",
        "data": data,
    }


def build_ask_user_cancelled_outcome(*, question: str, context: str) -> ToolOutcome:
    data: dict[str, Any] = {
        "question": question.strip(),
        "status": "cancelled",
    }
    if context.strip():
        data["context"] = context.strip()

    return {
        "ok": False,
        "tool": "ask_user",
        "error": "user_cancelled",
        "summary": "用户取消本轮任务（/exit）。",
        "data": data,
    }


def collect_human_reply(*, question: str, context: str) -> str | None:
    """阻塞等待终端输入。返回用户回复，/exit 返回 None。"""
    print(f"\n[human-in-the-loop] 等待用户回复")
    print(f"问题：{question}")
    if context.strip():
        print(f"背景：{context.strip()}")
    print("（输入回复后继续 Agent；/exit 取消本轮）")

    while True:
        reply = input("reply > ").strip()
        if reply.lower() == "/exit":
            return None
        if reply:
            return reply
        print("请输入非空回复，或 /exit 取消。")


def run_ask_user_with_human(
    arguments: dict[str, Any],
) -> tuple[ToolOutcome, str | None]:
    """校验参数 → 收集终端回复 → 构造 ToolOutcome。"""
    invalid = validate_ask_user_arguments(arguments)
    if invalid is not None:
        return invalid, None

    question = str(arguments.get("question", "")).strip()
    context = str(arguments.get("context", ""))

    user_reply = collect_human_reply(question=question, context=context)
    if user_reply is None:
        return build_ask_user_cancelled_outcome(question=question, context=context), None

    return build_ask_user_outcome(
        question=question,
        context=context,
        user_reply=user_reply,
    ), user_reply


# ── Tool 实例（仅用于 schema，handler 由 agent_loop 拦截处理）──

ASK_USER = Tool(
    name="ask_user",
    description=(
        "Pause and ask the human a clarifying or confirmation question. "
        "Use when the request is ambiguous, multiple interpretations exist, "
        "or before a risky replace_text. The agent waits for the user's reply "
        "before continuing."
    ),
    parameters={
        "type": "object",
        "properties": {
            "question": {
                "type": "string",
                "description": "Clear question for the human.",
            },
            "context": {
                "type": "string",
                "description": "Optional background (what you found, what you plan to do).",
            },
        },
        "required": ["question"],
        "additionalProperties": False,
    },
    handler=lambda args: {
        "ok": False,
        "tool": "ask_user",
        "error": "requires_human_input",
        "summary": "ask_user 须由 agent_loop 收集用户回复后生成 observation。",
        "data": {},
    },
)
