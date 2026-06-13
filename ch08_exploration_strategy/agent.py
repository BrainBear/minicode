import os

from dotenv import load_dotenv
from openai import OpenAI

from agent_loop import run_single_turn
from agent_types import Message

load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL_NAME = os.getenv("MODEL_NAME")
OPENAI_API_URL = os.getenv("OPENAI_API_URL")

SYSTEM_PROMPT = (
    "你是本章工作区（仅当前目录）的只读编程助手。"
    "你只能通过 list_files、search_text 和 read_file 了解代码库。"
    "你不能修改文件、运行 Shell 命令或访问本章目录以外的路径。"
    "在回答任何关于代码事实的问题之前，你必须先使用工具收集证据。"
    "优先使用 list_files 查看结构，search_text 定位符号，再用 read_file 检查实现。"
    "在最终回答中，基于工具观察结果引用具体的仓库相对路径（必要时附行号）。"
    "不要编造你没有读过的文件或代码。"
    "工具结果是 JSON 格式的观察值；在决定下一步之前，先读取 ok、summary 和 error 字段。"
)


def main() -> None:
    client = OpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_API_URL)

    messages: list[Message] = [
        {"role": "system", "content": SYSTEM_PROMPT},
    ]

    print("第 8 章：代码库探索与只读 Agent")
    print("输入问题开始对话，输入 /exit 结束。")
    print("推荐验收问题：")
    print("1. run_single_turn 函数定义在哪个文件？请简要说明其作用。")
    print("2. 本章目录下有哪些代码文件？它们各自负责什么？")
    print("3. format_observation 是在哪个文件里实现的？")
    print("探索顺序建议：list_files -> search_text -> read_file")

    while True:
        prompt = input("user > ").strip()

        if not prompt:
            continue

        if prompt.lower() == "/exit":
            print("结束对话。")
            break

        messages.append({"role": "user", "content": prompt})
        answer = run_single_turn(client, messages, model=OPENAI_MODEL_NAME)
        print(f"assistant > {answer}\n")


if __name__ == "__main__":
    main()
