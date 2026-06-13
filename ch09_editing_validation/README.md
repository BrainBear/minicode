# 第 9 章：编辑与验证

> Agent 的写入能力应来自可审查的最小动作，而不是另起炉灶生成整文件。

## 开头

只读 Agent 能在仓库里找证据，但不能改代码。真实 Coding Agent 需要受控写入。

如果允许模型一次性输出整份新文件，常见后果是：顺手改掉无关行、漏掉 import 或括号、难以审查 diff。

这一章引入最小编辑操作 `replace_text`：在唯一匹配的前提下，把 old_text 换成 new_text。不是 patch 行号格式，但足以表达"精准、小步、可审计"的编辑协议。

但 `replace_text` 的 `ok: true` 只表示编辑动作被程序接受，不表示文件内容符合预期。所以同时引入验证闭环：编辑、重新取证（同路径 read_file）、再汇报。

## 编辑协议防什么

| 情况 | 工具返回 | 含义 |
|------|----------|------|
| old_text 与文件不一致 | error: text_not_found | 未先 read_file 就猜内容 |
| old_text 出现多次 | error: ambiguous_match | 必须缩小上下文保证唯一匹配 |
| 路径逃出仓库 | error: path_escape | 与探索工具相同的沙箱 |

合格流程：read_file 复制精确片段、replace_text、observation 中 ok: true。

## 写后验证护栏

模型在 replace_text 成功后可能立刻输出总结，没有 read_file。待验证路径用 set 跟踪，支持同时编辑多个文件：

```text
[validation] 写后待验证: samples/patch_me.py
[validation] 阻止结束：须先 read_file 验证 samples/patch_me.py
```

编辑多个文件时：

```text
[validation] 写后待验证: a.py, b.py
[validation] 阻止结束：须先 read_file 验证 a.py、b.py
```

每 read_file 一个文件就从 set 中移除，全部读回后才允许结束。

read_file 后若内容仍不符合目标，observation 会如实呈现，模型应继续处理而不是宣称完成。护栏只保证"有没有读回"，不判断"任务目标是否达成"。

## 动手试试

```bash
uv run ch09_editing_validation/agent.py
```

推荐验收任务：

```text
把 samples/patch_me.py 中的 OLD_MARKER 替换成 NEW_MARKER
```

### 典型日志顺序

| 顺序 | 日志 |
|------|------|
| 1 | read_file |
| 2 | replace_text → [validation] 写后待验证 |
| 3 | read_file（同路径）→ [validation] 已通过 read_file 验证 |
| 4 | 最终文本回答 |

若模型在第 2 步后想结束，应看到 `[validation] 阻止结束` 再进入第 3 步。

## 模块分工

```text
ch09_editing_validation/
├── agent.py           # 入口与 SYSTEM_PROMPT
├── agent_loop.py      # 步进循环 + 验证护栏
├── agent_types.py     # Tool 类 + 类型别名
├── tool_registry.py   # 注册表：导入 4 个 Tool 实例 + run_tool 分发
├── observation.py     # 通用截断逻辑（不按工具名写 if/else）
├── explore_tools.py   # 探索三工具：Tool 实例 + 磁盘 IO + 路径沙箱
├── edit_tools.py      # replace_text：Tool 实例 + 写盘逻辑
├── validation.py      # pending 路径：置位、清除、nudge 文案
└── samples/patch_me.py  # 验收演示文件
```

与 ch08 的区别：新增 `edit_tools.py`（定义 REPLACE_TEXT Tool 实例），tool_registry.py 多一行导入。

```mermaid
flowchart TD
  read[read_file] --> exact[确认 old_text]
  exact --> replace[replace_text]
  replace --> pending[pending_verify_path]
  read2[read_file 同路径] --> clear[pending 清除]
  wantEnd[模型无 tool_calls] --> check{pending?}
  check -->|是| nudge[注入 validation 提示]
  check -->|否| endTurn[自然终止]
```

- edit_tools.py：唯一允许写文件的模块
- validation.py：纯函数，路径用 PurePosixPath 规范化
- agent_loop.py：工具循环后更新 pending_verify_path，自然终止前拦截

## 代码走读

### edit_tools.py

REPLACE_TEXT Tool 实例，schema 和 handler 紧挨在一起。handler 调用 `_run_replace_text`：

1. 解析路径并校验为可读写的普通文件
2. content.count(old_text)：0 → 失败；大于 1 → ambiguous_match；等于 1 → 替换并写入
3. 返回结构化 ToolOutcome

### validation.py

验证的核心问题：怎么确保模型改完文件后会回来读一遍？

解法是用一个 `set[str]` 跟踪"写过但还没读回"的文件路径。三个函数各管一件事：

**set_pending_after_edit** —— 编辑成功时，把路径加入 set。`edit_tools` 参数控制哪些工具触发验证（默认 `{"replace_text"}`）。

```python
def set_pending_after_edit(outcome, pending, edit_tools=frozenset({"replace_text"})):
    if outcome.get("tool") not in edit_tools or not outcome.get("ok"):
        return
    path = normalize_repo_path(outcome["data"]["path"])
    if path:
        pending.add(path)
```

**clear_pending_after_read** —— read_file 成功时，把路径从 set 移除。只移除路径匹配的，读其他文件不影响。

```python
def clear_pending_after_read(tool_name, outcome, pending):
    if tool_name != "read_file" or not outcome.get("ok"):
        return
    read_path = normalize_repo_path(outcome["data"]["path"])
    pending.discard(read_path)
```

**validation_nudge_user_message** —— 生成提示文案，告诉模型必须先读回哪些文件。

```python
def validation_nudge_user_message(paths):
    return f"[validation] 你刚编辑了 {'、'.join(sorted(paths))}，...必须先 read_file..."
```

### agent_loop.py 中的验证流程

每步工具执行后，调用两个函数更新 pending set：

```python
# 工具执行后
set_pending_after_edit(outcome, pending_verify)  # 编辑 → 加入
clear_pending_after_read(tool_name, outcome, pending_verify)  # 读回 → 移除
```

模型想结束时（无 tool_calls），检查 pending set：

```python
if not tool_calls:
    if pending_verify:
        # 还有文件没读回，注入 nudge 消息，不结束
        messages.append({"role": "user", "content": validation_nudge_user_message(pending_verify)})
        continue
    # 全部读回了，正常结束
    return answer
```

完整流程：

```text
step 1: replace_text(a.py)  → pending = {a.py}
step 2: read_file(a.py)     → pending = {}      → 可以结束
```

多文件场景：

```text
step 1: replace_text(a.py)  → pending = {a.py}
step 2: replace_text(b.py)  → pending = {a.py, b.py}
step 3: read_file(a.py)     → pending = {b.py}    → 还不能结束
step 4: read_file(b.py)     → pending = {}        → 可以结束
```

## 常见误区

**"replace_text ok 就说明改对了。"**
ok 只表示程序接受了编辑动作。磁盘上实际写成了什么，必须 read_file 回来才知道。

**"验证多此一举，浪费 API 调用。"**
一次 read_file 的成本远低于一次错误修改导致的调试时间。

## 本章收获

- replace_text 是最小编辑操作：精准、小步、可审计
- edit_tools.py 新增 REPLACE_TEXT Tool 实例，tool_registry.py 只多一行导入
- 写后必须 read_file 验证，不能只信任 replace_text 的 ok
- 验证护栏阻止"只替换不回读就结束"

## 下一站

验证读回了，但停止回复不等于任务成功。Agent 可能改完了代码、读回确认了，但改的不是用户想要的东西。

下一章引入人在回路（ask_user）：遇到不确定的需求时，Agent 主动向用户求助。
