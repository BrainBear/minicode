from dotenv import load_dotenv
from openai import OpenAI
import os

load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL_NAME = os.getenv("MODEL_NAME")
OPENAI_API_URL = os.getenv("OPENAI_API_URL")

SYSTEM_PROMPT = "你是一个乐于助人的生活助手。"


def build_messages(prompt: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]


def print_messages(messages: list[dict[str, str]]) -> None:
    print("\n[debug] 本轮发送给模型的 messages:")
    for message in messages:
        print(f"- {message['role']}: {message['content']}")
    print()


def main() -> None:
    client = OpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_API_URL)

    print("输入问题开始对话，输入 /exit 结束。")

    while True:
        prompt = input("user > ").strip()

        if not prompt:
            continue

        if prompt.lower() == "/exit":
            print("结束对话。")
            break

        messages = build_messages(prompt)
        print_messages(messages)

        response = client.chat.completions.create(
            model=OPENAI_MODEL_NAME,
            messages=messages,
            stream=False,
            reasoning_effort="high",
        )
        answer = response.choices[0].message.content or ""
        print(f"assistant > {answer}\n")


if __name__ == "__main__":
    main()
