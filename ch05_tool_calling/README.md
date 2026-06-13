# 第 5 章：工具调用

> 工具调用不是让模型直接拥有外部能力，而是让模型学会先提出结构化行动意图，再由本地代码执行。

## 开头

前四章，Agent 能连续运行，能记住上下文。但它只能做一件事：输出文本。

用户问"广州天气怎么样"，模型只能靠语言模式去猜。哪怕说得像真的，你也无法确认它是不是胡编的。

这一章引入工具调用。模型第一次学会：不直接回答，先表达"我想调用某个工具"，由本地 Python 代码执行工具，再把工具结果回传给模型，最后由模型基于结果组织自然语言回复。

## 动手试试

```bash
uv run ch05_tool_calling/agent.py
```

推荐先试这两组输入：

1. `广州的天气怎么样`
2. `杭州的天气怎么样`
3. `/exit`

## 成功路径：查询广州天气

模型没有直接给天气，而是先发起工具调用：

```text
[tool call] get_weather({"city": "广州"})
```

本地代码执行后返回：

```text
[tool result] 广州：阴，24°C，东风 2 级。
```

然后模型基于工具结果生成最终回答。

关键点：模型不是直接"知道了广州天气"，而是先借助工具拿到 observation，再把 observation 翻译成人类可读的话。

## 失败路径：查询杭州天气

模型同样先发起工具调用，但本地工具返回失败：

```text
[tool result] 获取杭州的天气失败：未找到相关数据。
```

模型的最终回复：

```text
assistant > 抱歉，目前查询杭州的天气数据失败了...
```

模型没有绕过工具去瞎编杭州天气，而是在理解了工具失败结果之后，把失败信息转述给用户。工具调用不是装饰，模型最终回答真的受工具 observation 约束。

## 完整终端日志

以下是一次实际运行的输出，你的结果可能略有差异：

```text
user > 广州的天气怎么样

[debug] 本轮发送给模型的 messages:
- system: 你是一个乐于助人的生活助手
- user: 广州的天气怎么样

[tool call] get_weather({"city": "广州"})
[tool result] 广州：阴，24°C，东风 2 级。

[debug] 本轮发送给模型的 messages:
- system: 你是一个乐于助人的生活助手
- user: 广州的天气怎么样
- assistant: 
- tool[call_00_xxx]: 广州：阴，24°C，东风 2 级。

assistant > 广州当前天气：阴天，气温 24°C，东风 2 级。

user > 杭州的天气怎么样

[debug] 本轮发送给模型的 messages:
- system: 你是一个乐于助人的生活助手
- user: 杭州的天气怎么样

[tool call] get_weather({"city": "杭州"})
[tool result] 获取杭州的天气失败：未找到相关数据。

[debug] 本轮发送给模型的 messages:
- system: 你是一个乐于助人的生活助手
- user: 杭州的天气怎么样
- assistant: 
- tool[call_01_xxx]: 获取杭州的天气失败：未找到相关数据。

assistant > 抱歉，目前查询杭州的天气数据失败了，该城市暂无数据。
```

注意几件事：

- 第一次请求后，模型返回的不是文本而是 tool_call
- 本地代码执行工具后，messages 里多了一条 tool 消息
- 第二次请求让模型看到 tool 结果，才生成最终回答
- 杭州失败时，模型没有绕过去编造天气，而是如实转述失败信息

## 工具调用协议：五步闭环

OpenAI 把 function calling 描述成多步对话协议，不是一次请求里顺手附带的小功能。核心五步：

1. 你的应用带着 `tools` 发起请求
2. 模型返回一个或多个 tool call
3. 你的应用在本地执行这些工具
4. 你的应用把 tool output 回传给模型
5. 模型返回最终回答，或者继续发起更多 tool call

### 第一步：声明工具 schema

```python
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Get the weather for a specific city.",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
                        "description": "The city name, such as Beijing or 北京.",
                    }
                },
                "required": ["city"],
                "additionalProperties": False,
            },
        },
    }
]
```

这份 schema 包含：`type`（固定 function）、`name`（工具名字）、`description`（告诉模型什么时候该用）、`parameters`（JSON Schema 定义输入参数形状）。`required` 和 `additionalProperties: false` 约束参数生成。

### 第二步：模型返回 tool_calls

```python
assistant_message = response.choices[0].message
tool_calls = assistant_message.tool_calls or []
```

assistant 这一轮不一定先给 `content`，也可能先给"我要调用哪个函数，参数是什么"。`tool_calls` 是列表，可能是零个、一个或多个。代码应该按列表处理，不要假设永远只有一个。

### 第三步：参数是 JSON 字符串

```python
arguments_text = tool_call.function.arguments
arguments = json.loads(arguments_text)
```

模型给的工具参数是 JSON 编码后的字符串，不是 Python 字典。解析失败时应用自己处理错误，不能假设模型一定生成合法 JSON。

### 第四步：tool_call_id 做配对

每个 `tool_call` 都带有唯一 ID，是"这次工具调用"和"这次工具调用结果"之间的关联键：

```python
messages.append(
    {
        "role": "tool",
        "tool_call_id": tool_call.id,
        "content": tool_result,
    }
)
```

如果模型一次返回多个工具调用，必须知道哪个工具结果对应哪个 `tool_call`。`tool_call.id` 和 `tool_call_id` 共同保证多工具场景下不会串线。

### 第五步：第二次请求

```python
final_response = client.chat.completions.create(
    model=OPENAI_MODEL_NAME,
    messages=messages,
    tools=TOOLS,
    stream=False,
    reasoning_effort="high",
)
```

很多人会问：本地代码已经拿到工具结果了，为什么不直接 print 给用户？你可以，但那就不是完整的 tool calling 协议闭环。第二次请求让模型基于 observation 生成更自然的最终回答，把工具结果整合进上下文，必要时继续发起更多工具调用。

## 工具返回值

工具返回给模型的结果通常就是一个字符串，格式由应用决定：

成功时：`return f"{city}：{weather}。"`
失败时：`return f"获取{city}的天气失败：未找到相关数据。"`

天气数据故意 hardcode 在本地字典里，不联网、不接真实 API。因为这章目标不是"做天气产品"，是"看清工具调用协议"。

## 当前实现的取舍

这一版覆盖了工具调用最核心的主链路：定义 tool、带上 tools 请求、读取 tool_calls、解析参数、本地执行、通过 tool_call_id 回填 tool output、再次请求拿最终回答。

还有三个进阶配置没有用到，但值得了解。

### tool_choice：控制模型是否调用工具

默认值是 `"auto"`，模型自己决定是否调用工具。其他选项：

- `"none"` — 强制模型不调用任何工具，只输出文本
- `"required"` — 强制模型必须调用至少一个工具
- `{"type": "function", "function": {"name": "get_weather"}}` — 强制调用指定函数

实际用途：当你的程序明确知道下一步应该调用某个工具时，可以用指定模式跳过模型的决策过程。比如用户明确说"查北京天气"，你可以直接 `tool_choice` 指向 `get_weather`，省掉模型自己判断的一步。

### strict：强制参数符合 schema

```python
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "strict": True,
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string"}
                },
                "required": ["city"],
                "additionalProperties": False,
            },
        },
    }
]
```

`strict: true` 时，模型保证生成的参数严格符合 JSON Schema：不会生成 schema 以外的字段，类型一定正确。这减少了参数解析失败的概率。

限制：`strict` 模式要求 `additionalProperties: false` 且所有字段都列在 `required` 里。如果你的工具需要可选参数，就不能用 strict。

### parallel_tool_calls：是否允许并行调用

默认值是 `true`，模型可以在一轮回复中同时返回多个 tool_call。比如用户问"北京和上海哪个更热"，模型可能一轮里同时请求两个城市的天气。

```python
response = client.chat.completions.create(
    ...,
    tools=TOOLS,
    parallel_tool_calls=False,  # 关闭并行
)
```

关闭后模型每次只能返回一个 tool_call。第六章会用到这个设置，让 step 演进更容易观察。

本章先把 call、execute、output、final response 这条链看透，后面再加复杂度。

## 代码走读

[agent.py](agent.py) 比上一章多了什么，按执行顺序：

第一步，定义硬编码天气数据。天气数据故意 hardcode 在本地字典里，不联网、不接真实 API。这章目标不是做天气产品，是看清工具调用协议。

```python
WEATHER_DATA = {
    "北京": "晴，25°C，东北风 2 级",
    "上海": "多云，28°C，东南风 3 级",
    "广州": "阴，24°C，东风 2 级",
    "深圳": "小雨，30°C，南风 2 级",
}
```

第二步，定义工具函数。只做一件事：根据城市名从本地字典里返回天气结果或失败信息。

```python
def get_weather(city: str) -> str:
    ...
```

第三步，在请求里注册工具 schema。和上一章相比，最大的新增就是 `tools=TOOLS`。没有这一项，模型根本不知道自己可以发起工具调用。

```python
response = client.chat.completions.create(
    model=OPENAI_MODEL_NAME,
    messages=messages,
    tools=TOOLS,
    stream=False,
    reasoning_effort="high",
)
```

第四步，识别模型返回的是普通文本还是 tool call。这是第一次让读者看到 assistant 响应不一定只有 content，它可能携带 tool_calls。

```python
assistant_message = response.choices[0].message
tool_calls = assistant_message.tool_calls or []
```

第五步，本地执行工具。把模型的"意图"变成真实执行。

```python
tool_result = execute_tool_call(tool_name, arguments_text)
```

第六步，把 tool 结果回填到 messages。没有这条 tool 消息，模型下一轮就无法基于 observation 形成最终回答。

```python
messages.append(
    {
        "role": "tool",
        "tool_call_id": tool_call.id,
        "content": tool_result,
    }
)
```

第七步，再次请求模型，生成最终回答。第二次请求不是重复问一遍，而是让模型在看见工具 observation 后，重新组织最终自然语言输出。

```python
final_response = client.chat.completions.create(
    model=OPENAI_MODEL_NAME,
    messages=messages,
    tools=TOOLS,
    stream=False,
    reasoning_effort="high",
)
```

## 运行后你应该看什么

运行后关注这条完整链路是否真的发生了：

- 用户先提出自然语言问题
- 模型先返回 tool call，而不是直接给最终答案
- 本地代码打印出 `[tool call] get_weather({...})`
- 本地代码执行工具，并打印 `[tool result] ...`
- messages 中新增一条 `assistant: <tool_calls>` 和一条 `tool: ...`
- 模型再基于 tool 结果生成最终自然语言回答

尤其关注杭州失败案例。它能证明：工具调用不是装饰，模型最终回答真的受工具 observation 约束。当 observation 是失败信息时，模型会把失败解释给用户，而不是自己绕开工具去编造答案。

## 常见误区

**"工具调用就是模型执行了代码。"**
模型不执行代码。它生成结构化意图（tool_call），本地代码负责执行。模型只看到执行结果。

**"拿到工具结果直接 print 就行，不需要第二次请求。"**
可以，但那就跳过了协议闭环。第二次请求让模型基于结果生成自然语言回答，必要时还能继续调用更多工具。

## 本章收获

- 工具调用 = 模型生成结构化意图 + 本地代码执行 + 结果回传模型
- tool_call_id 是配对钥匙，保证多工具场景不串线
- 工具参数是 JSON 字符串，需要本地解析
- 第二次请求是协议闭环的一部分，不是多余的

## 下一站

工具调用跑通了。但第五章是固定两步流程，真实 Agent 不能靠这种侥幸。

一旦模型可以连续多步决策，就必须回答：什么时候继续下一步，什么时候必须停下来。下一章解决循环控制。
