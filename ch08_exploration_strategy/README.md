# 第 8 章：代码库探索与只读 Agent

> Coding Agent 的第一版形态，往往是"带边界的只读专家"：靠工具在仓库里找证据，再组织成回答。

## 开头

真实仓库远大于模型的上下文窗口。Coding Agent 不能一次性把仓库塞进提示词，必须先探索再回答：列目录看清结构、搜文本定位符号、读片段精读实现。

这一章在第七章结构化 Observation 之上，接入只读工具链，把前八章能力收束成一个可验收的只读 Coding Agent。尚不能改文件、不能跑 shell，那是后面的事。

## 推荐探索顺序

| 步骤 | 工具 | 典型用途 |
|------|------|----------|
| 1 | list_files | 看当前目录下有哪些文件 |
| 2 | search_text | 搜函数定义落在哪些文件 |
| 3 | read_file | 读取命中文件的相关行 |

不必死记步数。模型可能一轮里连续调多个工具，关键是先取证、再回答。

## 安全边界

Agent 只能访问当前章节目录内的路径。`resolve_repo_path` 会拒绝 `../` 等逃出目录的路径，跳过 `.git`、`.venv`、`__pycache__` 等目录。

## 能力对照

| 章 | 解决的问题 | 在本章的体现 |
|----|------------|--------------|
| 1 | 边界 | SYSTEM_PROMPT 声明只读；三个探索工具；路径沙箱 |
| 2-3 | 请求与循环 | agent_loop.py |
| 4 | 多轮上下文 | main 中跨轮保留 messages |
| 5-6 | 工具调用与停止 | tool_registry.py、MAX_STEPS = 10 |
| 7 | 结构化 Observation | observation.py |
| 8 | 代码库探索 | explore_tools.py |

## 模块分工

```text
ch08_exploration_strategy/
├── agent.py           # 入口：只读 SYSTEM_PROMPT、验收问题提示
├── agent_loop.py      # run_single_turn、print_messages、步进循环
├── agent_types.py     # Tool 类 + Message / ToolOutcome 类型别名
├── tool_registry.py   # 注册表：导入 Tool 实例 + run_tool 分发
├── observation.py     # format_observation、按工具投影与截断
└── explore_tools.py   # 三个探索工具：Tool 实例 + 磁盘 IO + 路径沙箱
```

```mermaid
flowchart LR
  main[agent.main] --> loop[agent_loop.run_single_turn]
  loop --> run_tool[tool_registry.run_tool]
  run_tool --> explore[explore_tools]
  explore --> outcome[ToolOutcome]
  outcome --> format_obs[observation.format_observation]
  format_obs --> messages[messages role tool]
```

### 三层架构

```text
agent_types.py      定义 Tool 类（数据结构）
    ↑
explore_tools.py    使用 Tool 类，定义工具实例（schema + handler）+ 磁盘 IO
    ↑
tool_registry.py    导入工具实例，提供 run_tool 分发 + TOOLS schema 给 API
```

**Tool 类**（agent_types.py）：dataclass，包含 name、description、parameters、handler。`schema` 属性自动派生 OpenAI API 需要的格式。

**工具类别文件**（explore_tools.py）：每个工具的 schema 和 handler 紧挨在一起定义。路径沙箱、磁盘 IO 等实现也在同文件。

```python
LIST_FILES = Tool(
    name="list_files",
    description="List files and directories...",
    parameters={...},
    handler=lambda args: _run_list_files(str(args.get("path", ".")).strip() or "."),
)
```

**注册表**（tool_registry.py）：从工具类别文件导入 Tool 实例，注册到 ALL_TOOLS。新增工具类别只需加一行导入。

```python
from explore_tools import LIST_FILES, SEARCH_TEXT, READ_FILE
ALL_TOOLS = [LIST_FILES, SEARCH_TEXT, READ_FILE]
TOOLS = [t.schema for t in ALL_TOOLS]
```

后续 ch09 加编辑工具时，新增 `edit_tools.py`（导入 Tool，定义 REPLACE_TEXT），tool_registry.py 加一行导入即可。

### Observation 截断逻辑

observation.py 用通用逻辑处理所有工具，不按工具名写 if/else：

- 保留 data 中所有字段（不做字段白名单过滤）
- 列表字段：截断到 50 项
- 字符串字段：截断到 3000 字符
- 字段被截断时，observation 里加 `"truncated": true`，模型能看到数据不完整
- 整体 JSON 超过 4000 字符时，降级为只保留 ok/tool/summary（`"truncated": true`）

加工具时不用改 observation.py。

一个 observation 的示例（list_files 返回 60 个文件，截断到 50 个）：

```json
{
    "ok": true,
    "tool": "list_files",
    "summary": "列出目录 .，共 60 项",
    "data": {"path": ".", "entries": ["...50 项..."]},
    "truncated": true
}
```


## 动手试试

```bash
uv run ch08_exploration_strategy/agent.py
```

### 推荐验收问题

| 问题 | 通过标准 |
|------|----------|
| run_single_turn 函数定义在哪个文件？请简要说明其作用。 | 日志有 search_text / read_file；回答包含 agent_loop.py |
| 本章目录下有哪些代码文件？它们各自负责什么？ | 有 list_files；能列出各文件并说明分工 |
| format_observation 是在哪个文件里实现的？ | 有 search/read；指向 observation.py |

### 关注点

1. 回答代码问题前，终端出现探索工具调用与 JSON `[observation]`
2. `print_messages` 里 `tool[...]` 为结构化 JSON
3. 最终回答带具体路径

## 常见误区

**"把整个文件内容塞进 prompt 就行了。"**
真实仓库可能有几百个文件，每个文件几千行。探索工具让 Agent 按需取片段，而不是一次性全读。

**"只读 Agent 太弱了，没用。"**
只读是编辑的前提。先能安全地找代码，才能安全地改代码。

## 本章收获

- 三个只读工具：list_files、search_text、read_file
- Tool 类把 schema 和 handler 放在一起，加工具只需新增一个 Tool 实例
- 路径沙箱限制 Agent 只能访问当前目录
- Observation 用通用逻辑截断（按类型，不按工具名），截断后标记 `truncated`
- 先取证再回答，是 Coding Agent 的基本工作方式

## 下一站

只读 Agent 能在仓库里找证据了。但它不能改代码。下一章引入受控编辑能力（replace_text），加上写后验证闭环。
