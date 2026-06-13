# 第 2 章：跟模型说话的正确姿势

> Agent 的一切能力，都从一次结构化的请求-响应开始。

## 开头

很多人觉得调用大模型就是"给它一句话，它回一句话"。

这么理解会踩三个坑。以为模型有记忆，问完"你是谁"下一句以为它记得，但它不记得。把所有东西塞进一个字符串，不知道 system、user、assistant 的区别，导致模型行为不稳定。只看回复文本，忽略 finish_reason、usage 这些元信息，后面调试一脸懵。

这一章用一次最小的 API 调用，把这三个坑看清楚。

## 先跑起来

运行前先确保项目根目录有 `.env` 文件：

```bash
# .env
OPENAI_API_KEY=sk-xxx        # 你的 API Key
MODEL_NAME=gpt-4o-mini       # 模型名称
OPENAI_API_URL=https://api.openai.com/v1  # 接口地址（兼容接口可替换）
```

然后运行：

```bash
uv run ch02_request_response/agent.py
```

你应该看到模型回答了"你好，你是谁？"。看起来简单，但刚才到底发生了什么？

## OpenAI Python SDK 做了什么

你刚才运行的 [agent.py](agent.py) 没有手写 HTTP 请求。它用的是 OpenAI Python SDK，一层对 HTTP API 的 Python 封装。SDK 帮你做了三件事：用 Python 对象组织参数、自动带上 API Key 和 Base URL、把 JSON 响应解析成 Python 对象。

你不用关心底层 HTTP 细节，只需要理解"发什么、收什么"。

## 发出去的是什么

[agent.py](agent.py) 的核心代码：

```python
response = client.chat.completions.create(
    model=OPENAI_MODEL_NAME,
    messages=[
        {"role": "system", "content": "你是一个乐于助人的生活助手"},
        {"role": "user", "content": prompt},
    ],
    stream=False,
    reasoning_effort="high",
)
```

发出去的不是自然语言，是结构化请求。`create` 方法的每个参数都在告诉模型这次任务该怎么执行。

### model

用哪个模型。比如 `gpt-4o-mini` 或兼容接口提供的模型 ID。模型名写错，请求直接失败。

### messages

最重要的参数。不是普通字符串，是消息数组。每项有两个字段：`role`（谁说的）和 `content`（说了什么）。

三个核心角色。

**system** 是规则层。定义模型的全局行为边界和输出风格，更像系统级规则而不是聊天内容。

```python
{"role": "system", "content": "你是一个乐于助人的生活助手"}
```

你可以用它规定模型扮演什么角色、回答风格是简洁还是详细、哪些事情不能做。

**user** 是任务层。用户真正的问题或指令。

```python
{"role": "user", "content": "你好，你是谁？"}
```

user 消息才是这次任务的直接输入。

**assistant** 是历史输出层。模型在之前轮次里说过的话。这章还没用到它，因为我们只做单次请求。但下一章你会发现：如果要让模型"记住"它之前说过什么，就必须把历史 assistant 消息重新传回去。

三种角色可以这样记：system 管规则，user 管任务，assistant 管历史。后面进入工具调用时还会出现 tool 等更多角色，但不是本章重点。

### stream

`stream=False` 等服务端一次性返回完整结果。本教程主线保持 `stream=False`，方便在终端看清完整响应和调试日志。流式更适合产品 UI 的实时展示。

### reasoning_effort

推理强度。告诉模型回答前可以投入多大程度的推理预算。可以理解为"回答前多想一点还是少想一点"的开关。不是所有兼容接口都支持这个字段。

## 拿回来的是什么

你可能以为 `create` 返回的是文本。实际访问路径是：

```python
response.choices[0].message.content
```

四层：`response` → `choices[0]` → `message` → `content`。

完整响应长这样：

```json
{
    "id": "chatcmpl-xxx",
    "object": "chat.completion",
    "created": 1710000000,
    "model": "gpt-4o-mini",
    "choices": [
        {
            "index": 0,
            "finish_reason": "stop",
            "message": {
                "role": "assistant",
                "content": "你好，我是一个 AI 助手。"
            }
        }
    ],
    "usage": {
        "prompt_tokens": 18,
        "completion_tokens": 12,
        "total_tokens": 30
    }
}
```

重点不是每个字段都要背，而是理解：响应是对象，不是字符串。文本只是其中一个字段，其余字段为调试、计费、控制流和评估提供基础信息。

几个值得记住的字段。

**choices** 是候选列表，通常取 `choices[0]`。

**choices[0].message** 是模型给出的消息对象，包含 `role`（通常是 assistant）和 `content`（回复正文）。即便在响应内部，模型输出也是"带角色的消息对象"，不是裸文本。

**finish_reason** 是模型停止输出的原因。`stop` 是正常结束，`length` 是被长度截断。后面工具调用还会遇到 `tool_calls`。这个字段很重要：如果生成被截断，你不能误以为任务完成。

**usage** 记录 token 消耗。随着 Agent 进入多轮、带工具、带代码上下文的模式，usage 成为判断成本和上下文膨胀的关键信号。

所以"结构化输出"不是说本章要求模型输出 JSON，而是 SDK 返回的结果本身就是有清晰字段层次的结构化协议对象。

## 代码走读

把 [agent.py](agent.py) 从头走一遍：

```python
# 配置与代码分离
load_dotenv()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL_NAME = os.getenv("MODEL_NAME")
OPENAI_API_URL = os.getenv("OPENAI_API_URL")

# 创建客户端（认证 + 接口地址）
client = OpenAI(api_key=OPENAI_API_KEY, base_url=OPENAI_API_URL)

# 定义输入（故意用最简单的话，这章目标是理解协议，不是 Prompt Engineering）
prompt = "你好，你是谁？"

# 发起结构化请求
response = client.chat.completions.create(
    model=OPENAI_MODEL_NAME,
    messages=[
        {"role": "system", "content": "你是一个乐于助人的生活助手"},
        {"role": "user", "content": prompt},
    ],
    stream=False,
    reasoning_effort="high",
)

# 从结构化响应里取出文本
print(response.choices[0].message.content)
```

五步做了三件事：配置客户端、发请求、取结果。中间那步是核心，前面已经拆解过它的参数和返回值，这里看到的是它们在真实代码里怎么组合。

注意最后一步的取值路径：`response` → `choices[0]` → `message` → `content`。模型返回的是结构化对象，文本只是其中一个叶子节点。

## 常见误区

**messages 就是提示词，随便写就行。** messages 是有结构的。system 定规则，user 提问题，assistant 存历史。乱塞会导致模型行为不可预测。后面多轮对话时，维护 messages 的结构会越来越重要。

**响应只看 content 就够了。** finish_reason 告诉你模型是否正常结束，usage 告诉你花了多少 token。做 Agent 不看这些，后面调试会很痛苦。

**模型会记住之前的对话。** 不会。每次 create 调用都是独立的。不重新传入历史消息，模型不会记得之前的对话。想要"记忆"，自己维护 messages 数组。这是下一章的事。

## 本章收获

- 模型调用是结构化的请求-响应，不是"说句话回句话"
- OpenAI Python SDK 封装了 HTTP 细节，你只需要理解"发什么、收什么"
- create 方法四个关键参数：model、messages、stream、reasoning_effort
- messages 三种核心角色：system（规则）、user（任务）、assistant（历史）
- 响应是结构化对象，文本只是 content 字段
- finish_reason 和 usage 是调试和成本控制的关键

## 下一站

每次请求都是独立的，模型不会记住任何东西。想让 Agent 连续工作，得先有一个循环——不断读取用户输入、调用 API、输出结果。

下一章搭建最简单的 Agent Loop：一个无状态的 while 循环。
