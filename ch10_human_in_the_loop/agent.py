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
    "在回答或编辑之前，使用 list_files、search_text 和 read_file 进行探索。"
    "修改文件时，只能使用 replace_text：old_text 必须与文件内容完全匹配"
    "（包括空格和引号），且只能替换唯一匹配项。"
    "调用 replace_text 之前，先用 read_file 读取相关部分。"
    "replace_text 成功后，必须再次 read_file 同一路径验证磁盘上的变更。"
    "当用户请求不明确（哪个文件、哪个具体字符串或意图不清）时，"
    "在编辑之前调用 ask_user 提出清晰的问题并附上可选上下文。"
    "在对用户未确认的文件执行 replace_text 之前，当变更较大时用 ask_user 请求确认。"
    "ask_user 会暂停 Agent 等待人类回复；在后续步骤中使用回复内容。"
    "不要尝试重写整个文件或使用不存在的工具。"
    "你不能运行 Shell 命令或访问本章目录以外的路径。"
    "工具结果是 JSON 格式的观察值；在决定下一步之前，先读取 ok、summary 和 error 字段。"
)


def main() -> None:
    client = OpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_API_URL)

    messages: list[Message] = [
        {"role": "system", "content": SYSTEM_PROMPT},
    ]

    print("第 10 章：人在回路 (Human-in-the-Loop)")
    print("输入问题开始对话，输入 /exit 结束。")
    print("推荐验收 A（明确替换）：")
    print("  把 samples/patch_me.py 中的 OLD_MARKER 替换成 NEW_MARKER")
    print("推荐验收 B（模糊需求，应先 ask_user）：")
    print("  把 patch_me 里的标记改一下")
    print("期望日志：read_file → replace_text → read_file → 最终回答")
    print("观察终端中的 [validation]、[human-in-the-loop] 日志。")
    print("探索：list_files -> search_text -> read_file；编辑：replace_text；结束：自然终止")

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
