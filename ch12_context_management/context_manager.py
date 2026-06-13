from typing import Any

from openai import OpenAI

from agent_types import Message

MAX_MESSAGES = 20  # 测试用，故意设小方便触发压缩

SUMMARY_SYSTEM_PROMPT = (
    "你是一个对话摘要助手。把以下对话压缩成 3-5 句话，保留："
    "1. 用户的原始目标是什么"
    "2. 已经完成了哪些步骤"
    "3. 当前进展到哪里"
    "4. 遇到了什么问题或阻塞"
    "不要添加对话中没有的信息。用中文回复。"
)


def _format_messages_as_text(messages: list[Message]) -> str:
    """把消息列表格式化成可读文本，供模型摘要。"""
    lines = []
    for m in messages:
        role = m.get("role", "unknown")
        content = str(m.get("content", ""))

        if role == "system":
            continue  # 跳过 system
        elif role == "user":
            lines.append(f"用户：{content[:200]}")
        elif role == "assistant":
            # assistant 可能有 tool_calls
            tool_calls = m.get("tool_calls")
            if tool_calls:
                names = [tc["function"]["name"] for tc in tool_calls]
                lines.append(f"助手：调用了工具 {', '.join(names)}")
            elif content:
                lines.append(f"助手：{content[:200]}")
        elif role == "tool":
            # tool 消息只保留摘要部分
            lines.append(f"工具结果：{content[:150]}")

    return "\n".join(lines)


def summarize_with_model(
    messages: list[Message],
    client: OpenAI,
    model: str,
) -> str:
    """调用模型生成对话摘要。"""
    history_text = _format_messages_as_text(messages)

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
                {"role": "user", "content": history_text},
            ],
            max_tokens=300,
            stream=False,
        )
        content = response.choices[0].message.content
        if content:
            return content
        print("[memory] 摘要内容为空，回退到统计摘要")
        return _fallback_summary(messages)
    except Exception as e:
        print(f"[memory] 摘要 API 调用失败：{e}，回退到统计摘要")
        return _fallback_summary(messages)


def _fallback_summary(messages: list[Message]) -> str:
    """API 调用失败时的简单统计摘要。"""
    user_count = sum(1 for m in messages if m.get("role") == "user")
    tool_count = sum(1 for m in messages if m.get("role") == "tool")
    return f"用户提了 {user_count} 次问题，执行了 {tool_count} 次工具调用。"


def _strip_orphaned_tool_messages(messages: list[Message]) -> list[Message]:
    """去掉开头没有对应 assistant tool_calls 的孤立 tool 消息。"""
    result = list(messages)
    while result and result[0].get("role") == "tool":
        result.pop(0)
    return result


def maybe_compress(
    messages: list[Message],
    *,
    client: OpenAI,
    model: str,
    max_messages: int = MAX_MESSAGES,
) -> tuple[list[Message], bool]:
    """消息数超限时，调用模型压缩早期消息为摘要。"""
    if len(messages) <= max_messages:
        return messages, False

    # system 保留不动
    system = messages[0]

    # 要压缩的部分（system 之后、保留窗口之前）
    keep_recent = max_messages - 2  # 留 2 个位置给 system 和摘要消息
    old = messages[1 : -keep_recent]
    recent = messages[-keep_recent:]

    # 去掉 recent 开头的孤立 tool 消息（对应的 assistant tool_calls 在 old 里被压缩掉了）
    recent = _strip_orphaned_tool_messages(recent)

    summary = summarize_with_model(old, client, model)
    summary_msg: Message = {
        "role": "user",
        "content": f"[history] 之前的对话摘要：{summary}",
    }

    compressed = [system, summary_msg] + recent

    print(f"\n[memory] ── 上下文压缩 ──")
    print(f"  压缩前：{len(messages)} 条消息")
    print(f"  压缩掉：{len(old)} 条（{len(messages)} → {len(compressed)}）")
    print(f"  摘要：{summary}")
    print(f"[memory] ────────────────\n")

    return compressed, True
