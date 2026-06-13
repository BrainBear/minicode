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
    "你是本章工作区（仅当前目录）的编程助手，具备读取和受控编辑能力。"
    "用户可能通过 /plan 指令进入计划模式，此时你必须先调用 submit_plan 提交 2-8 步计划，"
    "然后逐步执行，每完成一步调用 mark_step_done。"
    "非计划模式下，直接使用探索和编辑工具完成任务。"
    "在回答或编辑之前，使用 list_files、search_text 和 read_file 进行探索。"
    "修改文件时，只能使用 replace_text：old_text 必须与文件内容完全匹配"
    "（包括空格和引号），且只能替换唯一匹配项。"
    "调用 replace_text 之前，先用 read_file 读取相关部分。"
    "replace_text 成功后，必须再次 read_file 同一路径验证磁盘上的变更。"
    "当用户请求不明确时，调用 ask_user 提出清晰的问题。"
    "不要尝试重写整个文件或使用不存在的工具。"
    "你不能运行 Shell 命令或访问本章目录以外的路径。"
    "工具结果是 JSON 格式的观察值；在决定下一步之前，先读取 ok、summary 和 error 字段。"
)


def main() -> None:
    client = OpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_API_URL)

    messages: list[Message] = [
        {"role": "system", "content": SYSTEM_PROMPT},
    ]

    print("第 11 章：计划模式 (Plan Mode)")
    print("输入问题直接执行（正常模式）。")
    print("输入 /plan + 问题进入计划模式（须先提交计划）。")
    print()
    print("示例：")
    print("  正常：把 samples/patch_me.py 中的 OLD_MARKER 替换成 NEW_MARKER")
    print("  计划：/plan 把 samples/patch_me.py 中的 OLD_MARKER 替换成 NEW_MARKER")
    print()
    print("正常模式期望日志：read_file → replace_text → read_file → 最终回答")
    print("计划模式期望日志：submit_plan → read_file → replace_text → mark_step_done → ...")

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
