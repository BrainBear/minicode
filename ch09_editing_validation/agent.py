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
    "replace_text 成功后，必须再次 read_file 同一路径验证磁盘上的变更，"
    "然后才能告诉用户任务完成。"
    "区分编辑动作成功（replace_text ok）和任务完成（通过 read_file 验证）。"
    "不要尝试重写整个文件或使用不存在的工具。"
    "你不能运行 Shell 命令或访问本章目录以外的路径。"
    "工具结果是 JSON 格式的观察值；在决定下一步之前，先读取 ok、summary 和 error 字段。"
)


def main() -> None:
    client = OpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_API_URL)

    messages: list[Message] = [
        {"role": "system", "content": SYSTEM_PROMPT},
    ]

    print("第 9 章：编辑与验证 (Editing & Validation)")
    print("输入问题开始对话，输入 /exit 结束。")
    print("推荐验收：")
    print(
        "先把 samples/patch_me.py 读一遍，"
        "再把 OLD_MARKER 替换成 NEW_MARKER，"
        "然后 read_file 验证，最后说明是否成功。"
    )
    print("观察终端中的 [validation] 日志。")
    print("探索：list_files -> search_text -> read_file；编辑：replace_text")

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
