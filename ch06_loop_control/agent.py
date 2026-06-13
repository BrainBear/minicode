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
    "如果用户要求比较多个城市，每次调用天气工具查询一个城市，"
    "等待每次工具结果，再决定是否需要继续。"
)

MAX_STEPS = 3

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
                        "description": "The city name, such as 北京 or 上海.",
                    }
                },
                "required": ["city"],
                "additionalProperties": False,
            },
        },
    }
]


def get_weather(city: str) -> str:
    weather = WEATHER_DATA.get(city.strip())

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


def run_single_turn(client: OpenAI, messages: list[Message]) -> str:
    for step in range(1, MAX_STEPS + 1):
        print(f"[step {step}] 开始处理当前任务")
        print_messages(messages)

        response = client.chat.completions.create(
            model=OPENAI_MODEL_NAME,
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

            tool_result = execute_tool_call(tool_name, arguments_text)
            print(f"[tool result] {tool_result}\n")

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": tool_result,
                }
            )

    timeout_message = f"已达到最大步骤数 {MAX_STEPS}，停止本轮任务。"
    messages.append({"role": "assistant", "content": timeout_message})
    print(f"[stop] 达到最大步骤数 {MAX_STEPS}，强制结束本轮任务。\n")
    return timeout_message


def main() -> None:
    client = OpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_API_URL)

    messages: list[Message] = [
        {"role": "system", "content": SYSTEM_PROMPT},
    ]

    print("输入问题开始对话，输入 /exit 结束。")
    print("推荐尝试：广州和深圳哪个更热？")

    while True:
        prompt = input("user > ").strip()

        if not prompt:
            continue

        if prompt.lower() == "/exit":
            print("结束对话。")
            break

        messages.append({"role": "user", "content": prompt})
        answer = run_single_turn(client, messages)
        print(f"assistant > {answer}\n")


if __name__ == "__main__":
    main()