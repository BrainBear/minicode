# 第 7 章：Observation 设计

> Agent 不仅要学会调用工具，还要学会用稳定形状把工具结果交给模型阅读。

## 开头

第六章能安全地多步调用工具，但工具结果还是随意的自然语言字符串：

```text
广州：阴，24°C，东风 2 级。
```

成功和失败的句式不统一，多步循环里每步 observation 的字段全靠模型从自然语言里猜。这一章只做一件事：把写回 `messages` 的内容改成形状固定的 JSON。

## 非结构化 vs 结构化

第六章（非结构化）：

```text
广州：阴，24°C，东风 2 级。
```

```text
获取杭州的天气失败：未找到相关数据。
```

第七章（结构化 JSON）：

```json
{"ok": true, "tool": "get_weather", "summary": "广州：阴，24°C，东风 2 级", "data": {"city": "广州", "weather": "阴，24°C，东风 2 级"}}
```

```json
{"ok": false, "tool": "get_weather", "error": "city_not_found", "summary": "未找到杭州的天气数据", "data": {"city": "杭州"}}
```

| 维度 | 非结构化 | 结构化 JSON |
|------|----------|-------------|
| 形状 | 每类结果一种说法 | 统一 ok / tool / summary |
| 成败判断 | 从措辞推断 | 直接读 ok |
| 多步比较 | 格式可能不一致 | 结构一致，便于累积推理 |
| 扩展 | 难以统一加截断 | 在 format_observation 一处扩展 |

## 执行层与观察层分离

```text
tool_call
  -> run_tool()              # 执行层：执行业务，得到 ToolOutcome
  -> format_observation()    # 观察层：序列化为 JSON
  -> messages.append(role=tool, content=...)
```

执行层关心"工具有没有跑通、业务数据是什么"。观察层关心"模型下一轮要读什么"。本章在观察层只做 `json.dumps`，下一章可以在同一函数里增加截断、字段白名单。

## ToolOutcome 字段约定

| 字段 | 含义 |
|------|------|
| ok | 是否成功 |
| tool | 工具名 |
| summary | 一句话摘要 |
| error | 失败时的机器可读码 |
| data | 与本次调用相关的结构化细节 |

## 代码走读

[agent.py](agent.py) 比上一章多了什么：

**run_get_weather 返回 ToolOutcome，不再返回字符串：**

```python
return {
    "ok": True,
    "tool": "get_weather",
    "summary": f"{normalized_city}：{weather}",
    "data": {"city": normalized_city, "weather": weather},
}
```

**format_observation 作为唯一写回出口：**

```python
def format_observation(outcome: ToolOutcome) -> str:
    return json.dumps(outcome, ensure_ascii=False)
```

**run_single_turn 里用 observation 回填：**

```python
outcome = run_tool(tool_name, arguments_text)
observation = format_observation(outcome)
print(f"[observation] {observation}\n")
messages.append({"role": "tool", "tool_call_id": tool_call.id, "content": observation})
```

其余步进循环、MAX_STEPS、print_messages 与第六章一致。

同一轮 API 响应里若带有多个 tool_calls，`for tool_call in tool_calls` 会在同一个 step 内依次执行并各写一条 JSON observation，然后再进入下一轮 step。

## 动手试试

```bash
uv run ch07_observation_design/agent.py
```

输入 `广州和深圳哪个更热？`，关注：

1. 每次工具执行后终端出现 `[observation]`，内容为紧凑 JSON
2. 下一轮 `[debug]` 里每条 `tool[...]` 与对应的 `[observation]` 一致，含 `ok`、`summary`
3. 两条 tool observation 的 JSON 结构相同，只有 data 里的值不同
4. 最终 assistant 回答基于 observation，不是编造

注意：模型分几步走完会随模型行为略有差异，不必强行对齐"一城一步共三步"。两个 `[observation]` 可能都出现在 step 1 里（模型一轮回复中同时要广州和深圳），step 2 做汇总回答。

## 运行后你应该看什么

以下是一次实际运行的输出（输入 `广州和深圳哪个更热？`），你的结果可能略有差异：

```text
user > 广州和深圳哪个更热？

[step 1] 开始处理当前任务
[debug] ... user: 广州和深圳哪个更热？
[tool call] get_weather({"city": "广州"})
[observation] {"ok": true, "tool": "get_weather", "summary": "广州：阴，24°C，东风 2 级", "data": {"city": "广州", "weather": "阴，24°C，东风 2 级"}}
[tool call] get_weather({"city": "深圳"})
[observation] {"ok": true, "tool": "get_weather", "summary": "深圳：小雨，30°C，南风 2 级", "data": {"city": "深圳", "weather": "小雨，30°C，南风 2 级"}}

[step 2] 开始处理当前任务
[debug] ...
3. assistant: <tool_calls>
   - get_weather({"city": "广州"})
   - get_weather({"city": "深圳"})
4. tool[call_00_xxx]: {"ok": true, "tool": "get_weather", "summary": "广州：阴，24°C，东风 2 级", ...}
5. tool[call_01_xxx]: {"ok": true, "tool": "get_weather", "summary": "深圳：小雨，30°C，南风 2 级", ...}

[stop] 第 2 步：模型返回最终文本，结束本轮任务。

assistant > 广州 24°C（阴），深圳 30°C（小雨），深圳更热。
```

注意几个关键点：

- step 1 里出现了两次 `[observation]`，都是紧凑 JSON，结构相同，只有 data 里的值不同
- step 2 的 `[debug]` 里，每条 `tool[...]` 与 step 1 的 `[observation]` 一致，含 `ok`、`summary`
- 两条 tool observation 的 JSON 结构完全相同（ok、tool、summary、data），只是城市和天气不同
- 最终 assistant 回答基于 observation，没有编造未出现在 JSON 里的城市

分清两个层次：`[step N]` 是一次 API 往返，循环护栏按它计数。单次 tool 执行是一个 tool_call 对应一条 `[observation]`。两个 `[observation]` 可以都出现在 step 1 里（模型一轮回复中同时要广州和深圳），step 2 做汇总回答。

## 常见误区

**"工具返回什么就写什么进 messages。"**
工具内部返回的数据可能很冗长。观察层负责裁剪成模型需要的格式，不是把原始数据全丢进去。

**"结构化 JSON 增加了复杂度，没必要。"**
多步 Agent 里，统一格式比"每句人话长得不一样"更利于模型稳定推理。格式统一后，加截断、过滤都在一处改。

## 本章收获

- Observation 是专门写给模型的结构化摘要，不是工具内部随便返回的字符串
- 执行层和观察层分离：run_tool 管业务，format_observation 管格式
- 统一 JSON 形状便于多步推理和后续扩展

## 下一站

Observation 设计好了。现在 Agent 有了完整的工具调用链、循环控制、结构化观察值。

但到目前为止工具只有天气查询。下一章接入真正的代码库探索工具（list_files、search_text、read_file），收束成一个可验收的只读 Coding Agent。
