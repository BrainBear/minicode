# 第 3 章：无状态 Agent Loop

> Agent 和单次请求的区别不是会不会记忆，而是会不会持续运行。

## 开头

上一章只完成了一次请求：一次输入、一次输出，程序结束。这还不能叫 Agent。

Agent 至少要有一个最基本的控制流：等待用户输入、发给模型、读取输出、回到下一轮继续等待。这就是最小的 Agent loop。

但这一章我们刻意只引入循环，不引入工作记忆。原因很重要：循环和记忆不是一回事。很多人把它们混在一起，以为程序进入 `while True`，模型就自动拥有了多轮上下文。完全不是这样。程序循环只代表 Python 代码在持续运行，模型记不记得上一轮取决于你有没有把历史消息重新放回 `messages`。

本章故意做一个无状态的 Agent loop：它看起来像在对话，但每一轮都只看当前输入。目的是让你亲手观察"为什么它会忘记"。

## 动手试试

```bash
uv run ch03_agent_loop/agent.py
```

按这个顺序输入：

1. `一加一等于多少`
2. `前面我问了你什么`
3. `/exit`

## 发生了什么

第一轮模型回答"一加一等于二"，没问题。

第二轮你问"前面我问了你什么"，模型可能会编造一段并不存在的对话历史，比如"根据我们的对话记录，您前面问的是：你为什么不理我……"。但从调试输出可以清楚看到，本轮发送给模型的 `messages` 里根本没有这些内容。

程序连续运行，不等于模型拥有连续记忆。模型不一定会老老实实说"不知道"，它会用看起来合理的内容把空白补上。这比单纯的遗忘更危险。

## 为什么它是无状态的

关键在 `build_messages` 函数：

```python
def build_messages(prompt: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]
```

每一轮循环，代码都重新生成一份全新的 `messages`：一个 system 消息，一个当前轮次的 user 消息。没有 `messages.append`，没有历史数组累积，没有上一轮 assistant 输出回填。

第一轮的用户输入不会进入第二轮请求，第一轮的 assistant 输出也不会进入第二轮请求。对模型来说，每一轮都是一个全新的请求。

"无状态"说的不是 Python 没有变量，而是发给模型的上下文没有跨轮次累积。

## 为什么要打印本轮 messages

代码在每一轮请求前都会打印实际发送给模型的 `messages`：

```python
def print_messages(messages: list[dict[str, str]]) -> None:
    print("\n[debug] 本轮发送给模型的 messages:")
    for message in messages:
        print(f"- {message['role']}: {message['content']}")
```

这一段不是为了功能，是为了教学可观测性。你能直接验证"这一轮到底给模型看了什么"：只有两条消息，不包含上一轮用户的问题，也不包含上一轮模型的回答。这比单纯讲概念更有说服力。

## 为什么用最简单的 system prompt

```python
SYSTEM_PROMPT = "你是一个乐于助人的生活助手. "
```

这一版刻意不去约束"没有历史时该怎么回答"。结果暴露了一个真实现象：模型不一定承认自己不知道，它可能根据当前问题的语气直接补出一段"像是之前发生过"的对话。这种补全表面流畅，本质是幻觉，不是记忆。

这比"直接回答不知道"更能说明为什么工作记忆是必要的。真实世界里最危险的情况不是模型停住，而是模型自信地说错。

## 代码走读

[agent.py](agent.py) 的核心结构：

```python
# 复用上一章的客户端初始化
# ...

# 最普通的 system prompt（不约束"无历史时怎么回答"）
SYSTEM_PROMPT = "你是一个乐于助人的生活助手. "

# 每轮重新构造 messages（无状态的关键）
def build_messages(prompt: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]

# Agent loop
while True:
    prompt = input("user > ").strip()
    # ...
    messages = build_messages(prompt)
    response = client.chat.completions.create(...)
    print(f"assistant > {answer}")
```

程序从"单次请求脚本"升级成"可持续运行的最小 Agent"。但它只是会循环，还不是会记忆。

## 代码走读详解

[agent.py](agent.py) 比上一章多了什么，按执行顺序：

第一步，复用上一章的客户端初始化。代码继续沿用上一章的环境变量和 OpenAI 客户端创建方式，因为这一章新增的核心不是"如何连模型"，而是"如何把一次请求放进循环"。

第二步，保留一个最普通的 system prompt。

```python
SYSTEM_PROMPT = "你是一个乐于助人的生活助手. "
```

这一版刻意不去约束"没有历史时该怎么回答"，就是为了让你观察模型在缺少上下文时最自然的反应。

第三步，每轮重新构造 messages。这就是无状态的关键。你会发现这里没有任何 `messages.append`、历史数组累积、上一轮 assistant 输出回填。每轮都从头构造，这正是它会遗忘的根源。

```python
def build_messages(prompt: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]
```

第四步，把本轮请求打印出来。这一段不是为了功能，而是为了教学可观测性。它让你能直接验证"这一轮到底给模型看了什么"。

```python
def print_messages(messages: list[dict[str, str]]) -> None:
    print("\n[debug] 本轮发送给模型的 messages:")
    for message in messages:
        print(f"- {message['role']}: {message['content']}")
```

第五步，进入真正的 Agent loop。这一段代表程序已经从"单次请求脚本"升级成"可持续运行的最小 Agent"。但请注意，它只是会循环，还不是会记忆。

```python
while True:
    prompt = input("user > ").strip()
    ...
    messages = build_messages(prompt)
    response = client.chat.completions.create(...)
    print(f"assistant > {answer}")
```

## 运行后你应该看什么

本章最关键的观察点不是回复内容本身，而是这两个现象同时出现：

- 程序明显处在一个持续运行的循环里
- 模型并没有拿到上一轮内容，却仍然可能编造"上一轮发生过什么"

更具体地说：

- 每次输入后，终端都会先打印本轮发送给模型的 messages
- 这份 messages 始终只包含 system 和当前轮次的 user
- 当你追问上一轮内容时，模型可能会像真的看过历史一样，编出一段并不存在的"对话记录"

也就是说，本章要你观察到的不是单纯的"遗忘"，而是：请求里没有历史，模型却会补全历史，这种补全不是记忆而是幻觉。

## 常见误区

**"程序还在跑，模型应该知道上一轮发生了什么。"**
不会。程序循环和模型记忆是两件事。模型只看 `messages` 里的内容，`messages` 里没有历史，它就不知道。

**"模型说'不知道'就说明它没记忆。"**
更危险的情况是它不说不知道，而是自信地编造。无状态 loop 里，模型可能会用幻觉伪装成"记住了"。

## 本章收获

- Agent loop 只解决程序如何连续工作，`messages` 的累积才解决模型如何记住现场
- 无状态 = 每轮重新构造 messages，没有跨轮次累积
- 没有上下文时，模型可能用幻觉伪装成"记住了"
- 打印本轮 messages 是最直接的可观测性手段

## 下一站

现在 Agent 能连续运行了，但每轮都"失忆"。怎么让它记住上一轮说过的话？

答案是：把历史消息保存下来，每次请求都带上去。这就是工作记忆，下一章的主题。
