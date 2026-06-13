# 第 10 章：人在回路

> 验证读回只证明"我看过磁盘上的结果"，需求不明确时应该问人，不是猜。

## 开头

前几章保证编辑后必须读回，但程序仍面临一个问题：模型返回一段文本就结束了，程序无法区分"任务完成"和"模型只是不想继续了"。

这一章引入 ask_user，让 Agent 在需求不明确时把控制权交还给人类，而不是靠猜。至于"任务是否真正成功"，真实 Agent 通常靠程序侧判断（文件是否被修改、测试是否通过），或者靠模型自己停止生成。本教程采用后者：模型不调工具时自然终止。

## ask_user

真实场景里，用户一句话可能缺信息（"改一下 patch_me 里的标记"），或即将做不可逆修改。此时不应猜，应把控制权交还给人类。

ask_user 流程：

1. 模型发起结构化提问（question + 可选 context）
2. 程序进入等待用户回复状态（终端 reply >）
3. 用户输入写入 tool observation，Agent 继续后续工具链

需求模糊却直接 replace_text 是常见失败。用户说"把 patch_me 里的标记改一下"，模型应先 read_file 取证，再 ask_user 确认要改成什么，收到 reply 后再 replace_text。

在 ask_user 等待时输入 /exit，observation 为 user_cancelled，本轮任务结束。

## 三层语义

| 层级 | 含义 | 信号 |
|------|------|------|
| 编辑动作 | 替换被程序接受 | replace_text ok |
| 验证 | 磁盘内容与读回一致 | 同路径 read_file 清除 pending |
| 人机交互 | 需求澄清或风险确认 | ask_user → reply > |

## 动手试试

```bash
uv run ch10_human_in_the_loop/agent.py
```

### 验收 A：明确替换

```text
把 samples/patch_me.py 中的 OLD_MARKER 替换成 NEW_MARKER
```

| step | 日志 |
|------|------|
| 1 | read_file |
| 2 | replace_text → [validation] 写后待验证 |
| 3 | read_file → [validation] 已通过 |
| 4 | 最终回答（自然终止） |

### 验收 B：模糊需求

```text
把 patch_me 里的标记改一下
```

| 阶段 | 日志 |
|------|------|
| 探索 | list_files / read_file |
| 问人 | ask_user → reply > |
| 编辑 | replace_text → [validation] 写后待验证 |
| 验证 | read_file → [validation] 已通过 |
| 结束 | 最终回答（自然终止） |

在 reply > 可回复：`samples/patch_me.py，把 OLD_MARKER 改成 NEW_MARKER`。

## 流程图

```mermaid
flowchart TD
  replace[replace_text ok] --> pending[pending set]
  read[read_file 同路径 ok] --> clear[pending 移除]
  wantEnd[模型无 tool_calls] --> vcheck{pending?}
  vcheck -->|是| vnudge[validation 提示]
  vcheck -->|否| endTurn[自然终止]

  ask[ask_user] --> wait[reply >]
  wait --> userReply[user_reply]
  userReply --> continue[继续工具链]
```

## 模块分工

```text
ch10_human_in_the_loop/
├── agent.py           # 入口：SYSTEM_PROMPT
├── agent_loop.py      # 步进循环 + validation + ask_user 拦截
├── agent_types.py     # Tool 类 + 类型别名
├── tool_registry.py   # 注册表：导入 5 个 Tool 实例 + run_tool 分发
├── observation.py     # 通用截断逻辑
├── explore_tools.py   # 探索三工具：Tool 实例 + 磁盘 IO + 路径沙箱
├── edit_tools.py      # replace_text：Tool 实例 + 写盘逻辑
├── validation.py      # pending set：置位、清除、nudge 文案
├── human_loop.py      # ask_user：Tool 实例 + 人类交互逻辑
└── samples/patch_me.py
```

与 ch09 的区别：新增 `human_loop.py`（ASK_USER Tool 实例），agent_loop.py 增加 ask_user 拦截逻辑。

## 代码走读

### 为什么 ask_user 不能走普通 run_tool

其他工具（list_files、replace_text 等）都是"请求 → 本地执行 → 返回结果"，全程不阻塞。但 ask_user 需要暂停 Agent，等待人类在终端输入回复，再继续。这是同步阻塞操作，不能放在 run_tool 的通用分发里。

所以 ask_user 的实现分两层：

1. **Tool 实例**（human_loop.py）：只提供 schema（给模型看），handler 返回错误
2. **拦截处理**（agent_loop.py）：检测到 ask_user 时，调用 human_loop 的专用函数

### human_loop.py 实现

**run_ask_user_with_human** 是核心函数，流程：

```text
模型返回 tool_call: ask_user({"question": "...", "context": "..."})
    ↓
validate_ask_user_arguments  → question 为空则返回错误
    ↓
collect_human_reply          → 打印问题，阻塞等待终端输入
    ↓
用户输入回复                  → 或 /exit 取消
    ↓
build_ask_user_outcome       → 构造 ok=True 的 ToolOutcome（含 user_reply）
build_ask_user_cancelled_outcome → 构造 ok=False 的 ToolOutcome（error=user_cancelled）
```

**collect_human_reply** 负责实际的人机交互：

```python
def collect_human_reply(*, question, context):
    print(f"\n[human-in-the-loop] 等待用户回复")
    print(f"问题：{question}")
    if context.strip():
        print(f"背景：{context.strip()}")
    print("（输入回复后继续 Agent；/exit 取消本轮）")

    while True:
        reply = input("reply > ").strip()
        if reply.lower() == "/exit":
            return None      # 取消
        if reply:
            return reply     # 正常回复
        print("请输入非空回复，或 /exit 取消。")
```

**返回的 ToolOutcome** 和普通工具一样，写入 messages 作为 observation：

```json
{
    "ok": true,
    "tool": "ask_user",
    "summary": "用户已回复：samples/patch_me.py，把 OLD_MARKER 改成 NEW_MARKER",
    "data": {
        "question": "你想改哪个文件的哪个标记？",
        "user_reply": "samples/patch_me.py，把 OLD_MARKER 改成 NEW_MARKER",
        "status": "answered"
    }
}
```

模型下一轮看到这个 observation，就知道用户的明确意图，可以继续执行。

### agent_loop.py 拦截

execute_tool_call 在分发前检测 ask_user：

```python
def execute_tool_call(tool_name, arguments_text):
    arguments, error_outcome = parse_tool_arguments(tool_name, arguments_text)
    if error_outcome is not None:
        return error_outcome, False

    if tool_name == "ask_user":
        outcome, _user_reply = run_ask_user_with_human(arguments)
        cancelled = outcome.get("error") == "user_cancelled"
        return outcome, cancelled

    return run_tool(tool_name, arguments_text), False
```

ask_user 走专用分支，其他工具走通用 run_tool。`cancelled` 标记用于检测用户是否输入了 /exit，是则立即结束本轮。

## 常见误区

**"需求不明确时，模型自己猜就行。"**
猜错了代价更高。用户说"改一下标记"，模型猜错了文件或字符串，改错地方还得回滚。一次 ask_user 的成本远低于一次错误修改。

**"ask_user 会拖慢流程。"**
不会。ask_user 只在需求确实模糊时触发。明确的需求不会走 ask_user。而且一次澄清省掉的返工时间远大于一次终端输入的时间。

## 本章收获

- ask_user 把人类输入变成结构化 observation，模型基于真实意图继续
- validation 用 set 跟踪多文件待验证状态
- 验证护栏阻止"只替换不回读就结束"
- "等待"是显式状态，不是程序卡住了

## 下一站

Agent 有了完整的编辑-验证-求助闭环。但复杂任务容易一步跨太大：未读就改、未验证就收尾、漏掉中间步骤。

下一章引入计划模式：用户通过 `/plan` 指令进入计划模式，Agent 必须先提交计划再逐步执行。
