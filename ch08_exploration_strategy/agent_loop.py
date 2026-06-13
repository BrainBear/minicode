from typing import Any

from openai import OpenAI

from observation import format_observation
from tool_registry import TOOLS, run_tool
from agent_types import Message

MAX_STEPS = 10


def assistant_message_to_dict(assistant_message: Any) -> Message:
    tool_calls = []

    for tool_call in assistant_message.tool_calls or []:
        tool_calls.append(
            {
                "id": tool_call.id,
                "type": tool_call.type,
                "function": {
                    "name": tool_call.function.name,
                    "arguments": tool_call.function.arguments,
                },
            }
        )

    return {
        "role": "assistant",
        "content": assistant_message.content or "",
        "tool_calls": tool_calls,
    }


def print_messages(messages: list[Message]) -> None:
    print("\n[debug] 当前完整 messages:")

    for index, message in enumerate(messages, start=1):
        role = str(message.get("role", "unknown"))

        if role == "tool":
            print(f"{index}. tool[{message.get('tool_call_id', '')}]: {message.get('content', '')}")
            continue

        tool_calls = message.get("tool_calls")
        if tool_calls:
            print(f"{index}. assistant: <tool_calls>")
            for tool_call in tool_calls:
                function = tool_call["function"]
                print(f"   - {function['name']}({function['arguments']})")
            continue

        print(f"{index}. {role}: {message.get('content', '')}")

    print()


def run_single_turn(client: OpenAI, messages: list[Message], *, model: str) -> str:
    for step in range(1, MAX_STEPS + 1):
        print(f"[step {step}] 开始处理当前任务")
        print_messages(messages)

        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=TOOLS,
            parallel_tool_calls=False,
            stream=False,
            reasoning_effort="high",
        )

        assistant_message = response.choices[0].message
        tool_calls = assistant_message.tool_calls or []

        if not tool_calls:
            answer = assistant_message.content or f"模型在第 {step} 步没有返回工具调用，也没有返回有效文本。"
            messages.append({"role": "assistant", "content": answer})
            print(f"[stop] 第 {step} 步：模型返回最终文本，结束本轮任务。\n")
            return answer

        messages.append(assistant_message_to_dict(assistant_message))

        for tool_call in tool_calls:
            tool_name = tool_call.function.name
            arguments_text = tool_call.function.arguments

            print(f"[tool call] {tool_name}({arguments_text})")

            outcome = run_tool(tool_name, arguments_text)
            observation = format_observation(outcome)
            print(f"[observation] {observation}\n")

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": observation,
                }
            )

    timeout_message = f"已达到最大步骤数 {MAX_STEPS}，停止本轮任务。"
    messages.append({"role": "assistant", "content": timeout_message})
    print(f"[stop] 达到最大步骤数 {MAX_STEPS}，强制结束本轮任务。\n")
    return timeout_message
