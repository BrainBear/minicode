# 第 11 章：计划模式

> 大任务先拆成可验证子目标，再逐步执行。比只在 Prompt 里写"请分步思考"更可靠。

## 开头

前几章的 Agent 收到任务直接执行。简单任务没问题，但复杂任务容易一步跨太大：未读就改、未验证就收尾、漏掉中间步骤。

这一章引入计划模式。用户通过 `/plan` 指令进入计划模式，Agent 必须先提交计划（2-8 步），再逐步执行，每完成一步标记进度。

## 正常模式 vs 计划模式

```text
# 正常模式（默认）—— 直接执行
user > 把 samples/patch_me.py 中的 OLD_MARKER 替换成 NEW_MARKER
# read_file → replace_text → read_file → 结束

# 计划模式 —— 先计划再执行
user > /plan 把 samples/patch_me.py 中的 OLD_MARKER 替换成 NEW_MARKER
# submit_plan → read_file → replace_text → mark_step_done → ... → 结束
```

## 计划模式的工具暴露

| 阶段 | 可用工具 |
|------|----------|
| submit_plan 前 | 只有 submit_plan |
| submit_plan 后 | list_files, search_text, read_file, replace_text, ask_user, mark_step_done |
| 全部 mark 完 | 自然终止 |

submit_plan 前，其他工具全部锁定。这强迫 Agent 先想清楚再动手。

## 动手试试

```bash
uv run ch11_plan_mode/agent.py
```

### 验收 A：正常模式

```text
把 samples/patch_me.py 中的 OLD_MARKER 替换成 NEW_MARKER
```

期望：直接执行，无 submit_plan。

### 验收 B：计划模式

```text
/plan 把 samples/patch_me.py 中的 OLD_MARKER 替换成 NEW_MARKER
```

| step | 日志 |
|------|------|
| 1 | submit_plan → 已提交 3 步计划 |
| 2 | read_file |
| 3 | replace_text → [validation] 写后待验证 |
| 4 | read_file → [validation] 已通过 |
| 5 | mark_step_done → progress 1/3 |
| 6 | mark_step_done → progress 2/3 |
| 7 | mark_step_done → progress 3/3 |
| 8 | 自然终止 |

## 流程图

```mermaid
flowchart TD
  user[/plan 指令] --> planMode[计划模式]
  user2[普通输入] --> normalMode[正常模式]

  planMode --> submit[submit_plan]
  submit --> execute[探索 / 编辑 / ask_user]
  execute --> mark[mark_step_done]
  mark --> execute
  mark --> done{全部完成?}
  done -->|是| end[自然终止]

  normalMode --> direct[直接执行]
  direct --> end2[自然终止]
```

## 模块分工

```text
ch11_plan_mode/
├── agent.py           # 入口：/plan 说明 + SYSTEM_PROMPT
├── agent_loop.py      # /plan 检测 + plan_mode 分支 + 工具过滤
├── agent_types.py     # Tool 类 + 类型别名
├── tool_registry.py   # 注册表：7 个 Tool 实例
├── observation.py     # 通用截断逻辑
├── explore_tools.py   # 探索工具
├── edit_tools.py      # replace_text
├── human_loop.py      # ask_user
├── validation.py      # 写后验证
├── task_plan.py       # PlanState + submit_plan + mark_step_done
└── samples/patch_me.py
```

与 ch10 的区别：新增 `task_plan.py`（PlanState + 两个 Tool 实例），agent_loop.py 增加 `/plan` 检测和工具过滤。

## 代码走读

### task_plan.py

PlanState 跟踪计划进度：

```python
@dataclass
class PlanState:
    steps: list[str]       # 计划步骤
    current_index: int     # 当前步骤索引
    submitted: bool        # 是否已提交
```

两个 Tool 实例的 handler 返回占位错误，实际处理由 agent_loop 拦截：

```python
SUBMIT_PLAN = Tool(name="submit_plan", ..., handler=lambda args: {"error": "handled_by_loop", ...})
MARK_STEP_DONE = Tool(name="mark_step_done", ..., handler=lambda args: {"error": "handled_by_loop", ...})
```

工具暴露规则（`SUBMIT_PLAN_TOOLS` 和 `EXECUTE_TOOLS` 是预定义的 frozenset 常量）：

```python
def resolve_exposed_tools(plan_state) -> set[str]:
    if not plan_state.submitted:
        return set(SUBMIT_PLAN_TOOLS)    # 未提交：只有 submit_plan
    return set(EXECUTE_TOOLS)            # 已提交：探索 + 编辑 + ask_user + mark_step_done
```

### agent_loop.py

**/plan 检测：**

```python
user_input = messages[-1].get("content", "")
plan_state = None
if user_input.startswith("/plan"):
    plan_state = PlanState()
    messages[-1]["content"] = user_input[5:].strip()
    print("[plan] 已进入计划模式，须先 submit_plan")
```

**工具过滤：**

```python
if plan_state:
    exposed = filter_exposed_tools(TOOLS, plan_state)
else:
    exposed = TOOLS

response = client.chat.completions.create(..., tools=exposed)
```

**工具拦截：**

```python
if tool_name == "submit_plan" and plan_state:
    outcome = run_submit_plan(args["steps"], plan_state)
elif tool_name == "mark_step_done" and plan_state:
    outcome = run_mark_step_done(args["note"], plan_state)
else:
    outcome = run_tool(tool_name, arguments_text)
```

**mark_step_done 后推进索引：**

```python
if tool_name == "mark_step_done" and outcome.get("ok") and plan_state:
    advance_plan_step(plan_state)
```

**计划未完成不能结束：**

```python
if plan_state and not plan_state.all_steps_done:
    messages.append({"role": "user", "content": plan_nudge_message(plan_state)})
    continue
```

## 常见误区

**"计划模式限制太多，直接执行更快。"**
简单任务确实如此。但复杂任务（多文件编辑、多步骤验证）计划模式防止遗漏步骤。这就是为什么用 `/plan` 指令切换，而不是始终要求计划。

**"submit_plan 步骤写得越细越好。"**
2-8 步就够了。太细的计划反而限制 Agent 的灵活性。计划是方向，不是脚本。

## 本章收获

- `/plan` 指令切换正常模式和计划模式
- submit_plan 前只有 submit_plan 可用，提交后工具逐步开放
- mark_step_done 逐步骤标记进度
- 全部 mark_step_done 完成后自然终止
- 计划模式防止大任务一步跨太大

## 下一站

Agent 有了计划模式，能拆分大任务逐步执行。但步骤一多，messages 越来越长，上下文窗口有限、成本增加。

下一章引入上下文管理：消息数超限时，把早期消息压缩成摘要。
