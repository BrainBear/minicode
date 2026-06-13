# 第 12 章：上下文管理

> messages 越来越长，上下文窗口有限，成本增加。需要压缩策略。

## 开头

前几章的 messages 只增不减。每步工具调用都会追加 assistant、tool 消息。步骤一多，messages 可能超过 N 条，带来两个问题：

1. 上下文窗口有限，超限后 API 报错
2. token 越多，成本越高

这一章引入上下文压缩：消息数超限时，把早期消息压缩成摘要，保留最近的消息不动。

## 压缩策略

```text
压缩前（15 条）：
[system, user, assistant, tool, assistant, tool, ..., user, assistant, tool]

压缩后（10 条）：
[system, "摘要：之前执行了 8 次工具调用...", 最近 8 条消息]
```

三条规则：

1. system 永远保留，不压缩
2. 最近 N 条消息保留不动
3. 超出的部分压缩成一条摘要消息

## 摘要生成

压缩时调用模型生成摘要，而不是简单统计。模型会从旧消息中提取：

- 用户的原始目标是什么
- 已经完成了哪些步骤
- 当前进展到哪里
- 遇到了什么问题

```text
[history] 之前的对话摘要：用户要求把 samples/patch_me.py 中的 OLD_MARKER 替换成 NEW_MARKER。已完成 read_file 读取文件内容，执行了 replace_text 替换，并通过 read_file 验证替换成功。计划模式下已提交 3 步计划，前 2 步已完成。
```

比统计摘要（"用户提了 3 次问题，执行了 8 次工具调用"）信息量大得多。

## 动手试试

```bash
uv run ch12_context_management/agent.py
```

### 验收：观察压缩触发

用计划模式执行一个多步任务，观察 `[memory]` 日志：

```text
/plan 把 samples/patch_me.py 中的 OLD_MARKER 替换成 NEW_MARKER
```

当 step 较多时，应该看到：

```text
[memory] 上下文压缩：当前 10 条消息
```

## 模块分工

```text
ch12_context_management/
├── agent.py             # 入口
├── agent_loop.py        # 每步调用 maybe_compress
├── context_manager.py   # maybe_compress + summarize_messages
├── ...（与 ch11 相同的基础文件）
└── samples/patch_me.py
```

与 ch11 的区别：新增 `context_manager.py`（~40 行），agent_loop.py 在每步 API 调用前加一行压缩。

## 代码走读

### context_manager.py

**summarize_with_model** — 调用模型生成摘要：

```python
def summarize_with_model(messages, client, model):
    history_text = _format_messages_as_text(messages)  # 消息→可读文本
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
            {"role": "user", "content": history_text},
        ],
        max_tokens=300,
    )
    return response.choices[0].message.content
```

SUMMARY_SYSTEM_PROMPT 指示模型保留用户目标、已完成步骤、当前进展、遇到的问题。API 调用失败时回退到简单统计。

**maybe_compress** — 超限时压缩，否则原样返回：

```python
def maybe_compress(messages, *, client, model, max_messages=10):
    if len(messages) <= max_messages:
        return messages, False

    system = messages[0]
    old = messages[1:-max_messages+2]       # 要压缩的部分
    recent = messages[-max_messages+2:]     # 保留最近的

    # 去掉 recent 开头的孤立 tool 消息（对应的 assistant tool_calls 在 old 里被压缩掉了）
    recent = _strip_orphaned_tool_messages(recent)

    summary = summarize_with_model(old, client, model)  # 调模型
    return [system, {"role": "user", "content": f"[history] {summary}"}] + recent, True
```

### agent_loop.py

每步 API 调用前加一行：

```python
for step in range(1, MAX_STEPS + 1):
    messages, compressed = maybe_compress(messages)
    if compressed:
        print(f"[memory] 上下文压缩：当前 {len(messages)} 条消息")

    response = client.chat.completions.create(messages=messages, ...)
```

## 常见误区

**"压缩会丢失重要信息。"**
会。模型摘要是尽力保留关键信息，但不保证一定准确。这是上下文窗口有限时的不得已做法，不是完美方案。好在文件还在磁盘上，模型随时可以重新 read_file 获取代码内容。真正的保障不是摘要，而是磁盘上的文件和工具。

**"MAX_MESSAGES 设大一点就不需要压缩了。"**
可以，但 token 越多成本越高。N 条消息对大部分任务够用。真正需要更多上下文时，模型可以重新 read_file。

**"为什么不用滑动窗口直接丢弃？"**
直接丢弃会让模型完全不知道之前发生了什么。摘要至少告诉它"之前做了什么"，比什么都没有好。

## 本章收获

- messages 只增不减，需要压缩策略
- 调用模型生成摘要，比统计信息保留更多上下文
- system 永远保留，最近消息保留，中间部分压缩
- 压缩会丢失细节，但模型可以重新 read_file 获取
- API 失败时回退到简单统计，保证不崩溃

## 下一站

到这里，你有了一个完整的 Coding Agent：探索、编辑、验证、计划、求助、上下文管理。

工程化扩展（CI 基准、全链路追踪等）可自行迭代，不再占用主线章节。
