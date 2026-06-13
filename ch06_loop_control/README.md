# 第 6 章：终止条件与循环控制

> 工具调用让 Agent 学会"做下一步"，循环控制让 Agent 学会"什么时候必须停下"。

## 开头

第五章是固定两步流程：请求一次、执行工具、请求一次、结束。容易让人误以为工具调用就是固定两步，做完自然结束。

真实 Agent 不能靠侥幸。一旦模型可以连续多步决策，两个问题立刻出现：什么时候继续下一步？什么时候必须停下来？

这一章引入两层护栏：模型给出最终文本时自然终止，步数达到上限时机械强制终止。重点从"工具调用协议"切换到"多步执行如何被安全控制"。

## 动手试试

```bash
uv run ch06_loop_control/agent.py
```

推荐两组输入：

1. `广州和深圳哪个更热？`
2. `北京，深圳，上海，广州哪个更热`
3. `/exit`

## 两个城市：自然终止

输入"广州和深圳哪个更热"，执行过程：

```text
user > 广州和深圳哪个更热？

[step 1] 开始处理当前任务
[debug] ... user: 广州和深圳哪个更热？
[tool call] get_weather({"city": "广州"})
[tool result] 广州：阴，24°C，东风 2 级。
[tool call] get_weather({"city": "深圳"})
[tool result] 深圳：小雨，30°C，南风 2 级。

[step 2] 开始处理当前任务
[debug] ... 3 条 tool 消息 ...
[stop] 第 2 步：模型返回最终文本，结束本轮任务。

assistant > 广州 24°C，深圳 30°C，深圳更热。
```

Agent 在第 2 步发现没有新的 tool call，assistant 给出了最终文本，程序正常停下。不是被强行打断。

## 四个城市：强制终止

输入"北京，深圳，上海，广州哪个更热"，因为 `MAX_STEPS = 3`：

```text
user > 北京，深圳，上海，广州哪个更热

[step 1] 开始处理当前任务
[debug] ... user: 北京，深圳，上海，广州哪个更热
[tool call] get_weather({"city": "北京"})
[tool result] 北京：晴，25°C，东北风 2 级。

[step 2] 开始处理当前任务
[debug] ... assistant: tool_calls ... tool: 北京结果 ...
[tool call] get_weather({"city": "深圳"})
[tool result] 深圳：小雨，30°C，南风 2 级。

[step 3] 开始处理当前任务
[debug] ... 两条 tool 消息 ...
[tool call] get_weather({"city": "上海"})
[tool result] 上海：多云，28°C，东南风 3 级。

[stop] 达到最大步骤数 3，强制结束本轮任务。

assistant > 已达到最大步骤数 3，停止本轮任务。
```

还差广州没查，也还没形成最终比较结果，步数上限就到了。程序不是非得等模型自己收工。执行步数超过上限时，系统主动切断当前任务。停止原因是程序定义的，不是模型决定的，不是任务真正完成了，而是安全护栏触发了。

## 内层 step loop

外层交互循环没变（等待输入、处理、回到下一轮）。新增的是内层执行循环：

```python
for step in range(1, MAX_STEPS + 1):
    ...
```

每条用户问题不再只固定走两次请求，而是在有限步数范围内持续推进。每一步都要重新判断继续还是停止。

## 自然终止

```python
if not tool_calls:
    answer = assistant_message.content or ...
    messages.append({"role": "assistant", "content": answer})
    return answer
```

没有新的 tool_calls，assistant 给出了最终文本，当前任务正常结束。

## 机械终止

```python
timeout_message = f"已达到最大步骤数 {MAX_STEPS}，停止本轮任务。"
messages.append({"role": "assistant", "content": timeout_message})
return timeout_message
```

循环走完，进入超时分支。停止原因是程序定义的，不是模型自己决定的。

## 为什么关闭并行工具调用

```python
parallel_tool_calls=False
```

如果不关掉，模型可能在同一轮里同时请求多个城市天气。那样更高效，但会让 step 演进变得不明显。这章目标不是优化吞吐量，是让读者看清楚 Agent 如何一步一步推进、每一步之后如何决定是否继续。

故意选择顺序执行，而不是最快执行。

## 循环控制 vs 完成判定

这两件事容易混淆。循环控制回答：这轮执行要不要继续下一步？程序什么时候必须停机？完成判定回答：任务目标有没有真正达成？停止之后能不能算成功？

四城市例子就是反例：程序确实停了，但任务显然没有完成。这章讲的是"停下"，不是"成功"。

## 代码走读

[agent.py](agent.py) 比上一章多了什么：

```python
MAX_STEPS = 3  # 硬上限，设小一点方便观察护栏触发

def run_single_turn(client, messages):
    for step in range(1, MAX_STEPS + 1):
        # 每步打印 step 与当前 messages
        print(f"[step {step}] 开始处理当前任务")
        # ... 请求模型 ...
        if not tool_calls:
            # 自然终止
            return answer
    # 循环耗尽，强制终止
    return timeout_message
```

从固定两段式变成步进式。每步打印 step 和 messages 是最重要的可观测性设计。

## 代码走读详解

[agent.py](agent.py) 比上一章多了什么，按执行顺序：

第一步，保留第五章的天气工具，但改变任务形态。没有新增第二个工具，仍然只保留 `get_weather(city)`。但示例任务从"单城市查询"换成"多城市比较"，这样单个工具就能在多步里重复触发，更适合观察 step 演进。

第二步，显式定义 MAX_STEPS。你当前这一版把它设成了 3，这正好让"强制终止"更容易被观察出来。如果这个值很大，读者就不容易直观看到护栏触发的时刻。

```python
MAX_STEPS = 3
```

第三步，把固定两段式改成 `run_single_turn(...)`。第五章是一段写死的"请求一次→执行工具→请求一次"。第六章变成了"在最大步数内持续推进当前任务，直到自然结束或被强制停止"。

```python
def run_single_turn(client, messages):
    for step in range(1, MAX_STEPS + 1):
        ...
```

第四步，每一步都打印 step 与当前 messages。这一段是本章最重要的可观测性设计。没有它，读者只能看到最后答案，看不到现在是在第几步、当前累积了哪些 observation、为什么这一轮会继续或停止。

```python
print(f"[step {step}] 开始处理当前任务")
print_messages(messages)
```

第五步，没有新的 tool_calls 时自然返回。

```python
if not tool_calls:
    answer = assistant_message.content or ...
    messages.append({"role": "assistant", "content": answer})
    print(f"[stop] 第 {step} 步：模型返回最终文本，结束本轮任务。\n")
    return answer
```

第六步，循环耗尽时触发强制终止。

```python
timeout_message = f"已达到最大步骤数 {MAX_STEPS}，停止本轮任务。"
messages.append({"role": "assistant", "content": timeout_message})
print(f"[stop] 达到最大步骤数 {MAX_STEPS}，强制结束本轮任务。\n")
return timeout_message
```

## 运行后你应该看什么

最重要的观察点不是天气比较结果是否正确，而是你能清楚看到两种不同的停止方式。

你应该重点观察这三件事：

- 每一轮内部执行都会显示 `[step 1]`、`[step 2]`、`[step 3]`
- 两城市查询会在第 3 步出现自然终止日志
- 四城市查询会在第 3 步后触发 MAX_STEPS 强制终止

你应该真正理解的结论：

- Agent 的推进不是一次写死两段，而是步进式的
- Agent 的停止既可以是自然停止，也可以是机械停止
- 机械停止不代表任务成功，只代表程序安全停机了

## 常见误区

**"MAX_STEPS 设大一点就不会被截断。"**
可以，但截断不是 bug，是安全护栏。设太大，Agent 可能在错误方向上跑很久才停。

**"程序停了就说明任务完成了。"**
机械终止不代表任务成功，只代表程序安全停机了。

## 本章收获

- Agent 的推进是步进式的，不是固定两段
- 自然终止：模型没有新 tool_calls，给出最终文本
- 机械终止：步数达到 MAX_STEPS，程序强制停机
- 机械停止不代表任务成功，只代表程序安全停机

## 下一站

Agent 现在能安全地多步调用工具了。但工具结果还是随意的自然语言字符串，格式不统一。

下一章把工具结果改成结构化 JSON，让模型更容易稳定解析。