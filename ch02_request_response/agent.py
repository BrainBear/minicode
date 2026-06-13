from dotenv import load_dotenv
from openai import OpenAI
import os

load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL_NAME = os.getenv("MODEL_NAME")
OPENAI_API_URL = os.getenv("OPENAI_API_URL")


def main() -> None:
    client = OpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_API_URL)

    prompt = "你好，你是谁？"

    response = client.chat.completions.create(
        model=OPENAI_MODEL_NAME,
        messages=[
            {"role": "system", "content": "你是一个乐于助人的生活助手"},
            {"role": "user", "content": prompt},
        ],
        stream=False,
        reasoning_effort="high",
    )
    print(response.choices[0].message.content)


if __name__ == "__main__":
    main()

