from typing import Any

from openai import OpenAI

from agent_types import Message, ToolOutcome
from context_manager import maybe_compress
from human_loop import run_ask_user_with_human
from observation import format_observation
from task_plan import (
    PlanState,
    advance_plan_step,
    filter_exposed_tools,
    format_plan_log,
    is_tool_allowed,
    plan_nudge_message,
    run_mark_step_done,
    run_submit_plan,
    tool_not_allowed_outcome,
)
from tool_registry import TOOLS, parse_tool_arguments, run_tool
from validation import (
    clear_pending_after_read,
    set_pending_after_edit,
    validation_nudge_user_message,
)

MAX_STEPS = 12


def assistant_message_to_dict(assistant_message: Any) -> Message:
    tool_calls = []

    for tool_call in assistant_message.tool_calls or []:
        tool_calls.append(
            {
                "id": tool_call.id,
                "type": tool_call.type,
                "function": {
                    "name": tool_call.function.name,
                    "arguments": tool_call.function.arguments,
                },
            }
        )

    return {
        "role": "assistant",
        "content": assistant_message.content or "",
        "tool_calls": tool_calls,
    }


def print_messages(messages: list[Message]) -> None:
    print("\n[debug] 当前完整 messages:")

    for index, message in enumerate(messages, start=1):
        role = str(message.get("role", "unknown"))

        if role == "tool":
            print(f"{index}. tool[{message.get('tool_call_id', '')}]: {message.get('content', '')}")
            continue

        tool_calls = message.get("tool_calls")
        if tool_calls:
            print(f"{index}. assistant: <tool_calls>")
            for tool_call in tool_calls:
                function = tool_call["function"]
                print(f"   - {function['name']}({function['arguments']})")
            continue

        print(f"{index}. {role}: {message.get('content', '')}")

    print()


def execute_tool_call(
    tool_name: str,
    arguments_text: str,
    plan_state: PlanState | None,
) -> tuple[ToolOutcome, bool]:
    arguments, error_outcome = parse_tool_arguments(tool_name, arguments_text)
    if error_outcome is not None:
        return error_outcome, False

    assert arguments is not None

    if tool_name == "ask_user":
        outcome, _user_reply = run_ask_user_with_human(arguments)
        cancelled = outcome.get("error") == "user_cancelled"
        return outcome, cancelled

    if tool_name == "submit_plan" and plan_state is not None:
        return run_submit_plan(arguments.get("steps", []), plan_state), False

    if tool_name == "mark_step_done" and plan_state is not None:
        return run_mark_step_done(arguments.get("note", ""), plan_state), False

    return run_tool(tool_name, arguments_text), False


def run_single_turn(
    client: OpenAI,
    messages: list[Message],
    *,
    model: str,
) -> str:
    # 检测 /plan 指令
    user_input = messages[-1].get("content", "") if messages else ""
    plan_state = None
    if isinstance(user_input, str) and user_input.startswith("/plan"):
        plan_state = PlanState()
        messages[-1]["content"] = user_input[5:].strip()
        print("[plan] 已进入计划模式，须先 submit_plan")

    pending_verify: set[str] = set()

    for step in range(1, MAX_STEPS + 1):
        # ── 上下文压缩 ──
        messages, compressed = maybe_compress(messages, client=client, model=model)
        if compressed:
            print(f"[memory] 上下文压缩：当前 {len(messages)} 条消息")

        # 过滤工具列表
        if plan_state:
            exposed = filter_exposed_tools(TOOLS, plan_state)
            print(f"[tool-selection] 当前暴露: {', '.join(sorted(t['function']['name'] for t in exposed))}")
        else:
            exposed = TOOLS

        print(f"[step {step}] 开始处理当前任务")
        print_messages(messages)

        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=exposed,
            parallel_tool_calls=False,
            stream=False,
            reasoning_effort="high",
        )

        assistant_message = response.choices[0].message
        tool_calls = assistant_message.tool_calls or []

        if not tool_calls:
            if plan_state and not plan_state.all_steps_done:
                print(f"[plan] {plan_nudge_message(plan_state)}\n")
                messages.append({"role": "user", "content": plan_nudge_message(plan_state)})
                continue

            if pending_verify:
                paths = "、".join(sorted(pending_verify))
                print(f"[validation] 阻止结束：须先 read_file 验证 {paths}\n")
                messages.append({"role": "user", "content": validation_nudge_user_message(pending_verify)})
                continue

            answer = assistant_message.content or f"模型在第 {step} 步没有返回工具调用，也没有返回有效文本。"
            messages.append({"role": "assistant", "content": answer})
            print(f"[stop] 第 {step} 步：模型返回最终文本，结束本轮任务。\n")
            return answer

        messages.append(assistant_message_to_dict(assistant_message))

        for tool_call in tool_calls:
            tool_name = tool_call.function.name
            arguments_text = tool_call.function.arguments

            if plan_state and not is_tool_allowed(tool_name, plan_state):
                outcome = tool_not_allowed_outcome(tool_name, plan_state)
                print(f"[tool-selection] 拒绝 {tool_name}")
            else:
                print(f"[tool call] {tool_name}({arguments_text})")
                outcome, user_cancelled = execute_tool_call(tool_name, arguments_text, plan_state)

                if user_cancelled:
                    answer = "用户已取消本轮任务。"
                    messages.append({"role": "assistant", "content": answer})
                    print("[human-in-the-loop] 用户取消，结束本轮。\n")
                    return answer

            observation = format_observation(outcome)
            print(f"[observation] {observation}\n")

            messages.append({"role": "tool", "tool_call_id": tool_call.id, "content": observation})

            if tool_name == "mark_step_done" and outcome.get("ok") and plan_state:
                advance_plan_step(plan_state)
                print(f"[plan] {format_plan_log(plan_state)}")

            set_pending_after_edit(outcome, pending_verify)
            if pending_verify:
                print(f"[validation] 写后待验证: {', '.join(sorted(pending_verify))}")

            previous_count = len(pending_verify)
            clear_pending_after_read(tool_name, outcome, pending_verify)
            if previous_count > len(pending_verify):
                print("[validation] 已通过 read_file 验证")

    timeout_message = f"已达到最大步骤数 {MAX_STEPS}，停止本轮任务。"
    messages.append({"role": "assistant", "content": timeout_message})
    print(f"[stop] 达到最大步骤数 {MAX_STEPS}，强制结束本轮任务。\n")
    return timeout_message
