from datetime import datetime
import json
import os
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL_NAME = os.getenv("MODEL_NAME")
OPENAI_API_URL = os.getenv("OPENAI_API_URL")

SYSTEM_PROMPT = (
    "你是一个乐于助人的生活助手。"
    "用户问天气时，使用提供的工具而不是编造答案。"
)

Message = dict[str, Any]

WEATHER_DATA = {
    "北京": "晴，25°C，东北风 2 级",
    "上海": "多云，28°C，东南风 3 级",
    "广州": "阴，24°C，东风 2 级",
    "深圳": "小雨，30°C，南风 2 级",
}

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Get the weather for a specific city.",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
                        "description": "The city name, such as Beijing or 北京.",
                    }
                },
                "required": ["city"],
                "additionalProperties": False,
            },
        },
    }
]


def get_weather(city: str) -> str:
    city_key = city.strip().lower()
    weather = WEATHER_DATA.get(city_key)

    if weather is None:
        return f"获取{city}的天气失败：未找到相关数据。"

    return f"{city}：{weather}。"


def execute_tool_call(tool_name: str, arguments_text: str) -> str:
    try:
        arguments = json.loads(arguments_text) if arguments_text else {}
    except json.JSONDecodeError:
        return f"工具参数解析失败：{arguments_text}"

    if tool_name == "get_weather":
        city = str(arguments.get("city", "")).strip()
        if not city:
            return "参数错误：缺少 city。"
        return get_weather(city)

    return f"未知工具：{tool_name}"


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


def main() -> None:
    client = OpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_API_URL)

    messages: list[Message] = [
        {"role": "system", "content": SYSTEM_PROMPT},
    ]

    print("输入问题开始对话，输入 /exit 结束。")

    while True:
        prompt = input("user > ").strip()

        if not prompt:
            continue

        if prompt.lower() == "/exit":
            print("结束对话。")
            break

        messages.append({"role": "user", "content": prompt})
        print_messages(messages)

        response = client.chat.completions.create(
            model=OPENAI_MODEL_NAME,
            messages=messages,
            tools=TOOLS,
            stream=False,
            reasoning_effort="high",
        )

        assistant_message = response.choices[0].message
        tool_calls = assistant_message.tool_calls or []

        if not tool_calls:
            answer = assistant_message.content or ""
            messages.append({"role": "assistant", "content": answer})
            print(f"assistant > {answer}\n")
            continue

        messages.append(assistant_message_to_dict(assistant_message))

        for tool_call in tool_calls:
            tool_name = tool_call.function.name
            arguments_text = tool_call.function.arguments

            print(f"[tool call] {tool_name}({arguments_text})")

            tool_result = execute_tool_call(tool_name, arguments_text)
            print(f"[tool result] {tool_result}\n")

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": tool_result,
                }
            )

        print_messages(messages)

        final_response = client.chat.completions.create(
            model=OPENAI_MODEL_NAME,
            messages=messages,
            tools=TOOLS,
            stream=False,
            reasoning_effort="high",
        )

        final_answer = final_response.choices[0].message.content or ""
        messages.append({"role": "assistant", "content": final_answer})
        print(f"assistant > {final_answer}\n")


if __name__ == "__main__":
    main()