from dotenv import load_dotenv
from openai import OpenAI
import os

load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL_NAME = os.getenv("MODEL_NAME")
OPENAI_API_URL = os.getenv("OPENAI_API_URL")

SYSTEM_PROMPT = "你是一个乐于助人的生活助手。"


def print_messages(messages: list[dict[str, str]]) -> None:
    print("\n[debug] 当前完整 messages:")
    for index, message in enumerate(messages, start=1):
        print(f"{index}. {message['role']}: {message['content']}")
    print()


def main() -> None:
    client = OpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_API_URL)

    messages: list[dict[str, str]] = [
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
            stream=False,
            reasoning_effort="high",
        )

        answer = response.choices[0].message.content or ""
        print(f"assistant > {answer}\n")

        messages.append({"role": "assistant", "content": answer})


if __name__ == "__main__":
    main()