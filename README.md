# minicode

从零手搓 Coding Agent 的渐进式学习项目。

不用现成框架，每章一个最小实现，从一次 API 调用开始，逐步搭建一个能搜索、编辑、验证、计划、管理上下文的完整 Coding Agent。

## 如何使用

每章独立，进入 `chXX_...` 目录，读 `README.md`，运行 `agent.py`。

路线图参考 [plan.md](./plan.md)。

## 环境准备

### 1. 安装 uv

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 2. 配置环境变量

```bash
cp .env.example .env
```

编辑 `.env`，填入你的 API Key 和模型配置：

```env
OPENAI_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxxxxx
MODEL_NAME=deepseek-v4-flash
OPENAI_API_URL=https://api.deepseek.com
```

### 3. 运行

```bash
uv run ch02_request_response/agent.py
```

uv 会自动创建虚拟环境、安装依赖（`pyproject.toml` 中的 `openai` 和 `dotenv`）、运行脚本。不需要手动 `uv venv` 或 `pip install`。

## 12 章路线图

| 章 | 目录 | 主题 |
|----|------|------|
| 1 | ch01_overview | 项目综述 |
| 2 | ch02_request_response | 请求响应协议 |
| 3 | ch03_agent_loop | 无状态 Agent Loop |
| 4 | ch04_working_memory | 工作记忆 |
| 5 | ch05_tool_calling | 工具调用 |
| 6 | ch06_loop_control | 循环控制与终止条件 |
| 7 | ch07_observation_design | Observation 结构化设计 |
| 8 | ch08_exploration_strategy | 代码库探索与只读 Agent |
| 9 | ch09_editing_validation | 编辑与验证 |
| 10 | ch10_human_in_the_loop | 人在回路 |
| 11 | ch11_plan_mode | 计划模式 |
| 12 | ch12_context_management | 上下文管理 |

## 开始学习

进入 `ch01_overview/` 开始旅程
