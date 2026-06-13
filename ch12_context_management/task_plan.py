from dataclasses import dataclass, field

from agent_types import Tool, ToolOutcome

MIN_PLAN_STEPS = 2
MAX_PLAN_STEPS = 8

SUBMIT_PLAN_TOOLS = frozenset({"submit_plan"})
EXECUTE_TOOLS = frozenset({"list_files", "search_text", "read_file", "replace_text", "ask_user", "mark_step_done"})


@dataclass
class PlanState:
    steps: list[str] = field(default_factory=list)
    current_index: int = 0
    submitted: bool = False

    @property
    def all_steps_done(self) -> bool:
        return self.submitted and self.current_index >= len(self.steps)

    def current_step(self) -> str | None:
        if not self.submitted or self.all_steps_done:
            return None
        return self.steps[self.current_index]

    def progress_label(self) -> str:
        if not self.submitted:
            return "未提交计划"
        if self.all_steps_done:
            return f"计划已全部完成 ({len(self.steps)}/{len(self.steps)})"
        return f"子任务 {self.current_index + 1}/{len(self.steps)}"


# ── 工具实现 ──────────────────────────────────────────────


def run_submit_plan(steps: list, plan_state: PlanState) -> ToolOutcome:
    if not isinstance(steps, list):
        return {
            "ok": False, "tool": "submit_plan", "error": "invalid_arguments",
            "summary": "参数错误：steps 必须是字符串数组。",
            "data": {},
        }

    normalized = [str(s).strip() for s in steps if str(s).strip()]

    if len(normalized) < MIN_PLAN_STEPS:
        return {
            "ok": False, "tool": "submit_plan", "error": "invalid_arguments",
            "summary": f"计划至少包含 {MIN_PLAN_STEPS} 个非空步骤。",
            "data": {"step_count": len(normalized)},
        }

    if len(normalized) > MAX_PLAN_STEPS:
        return {
            "ok": False, "tool": "submit_plan", "error": "invalid_arguments",
            "summary": f"计划最多 {MAX_PLAN_STEPS} 个步骤。",
            "data": {"step_count": len(normalized)},
        }

    plan_state.steps = normalized
    plan_state.current_index = 0
    plan_state.submitted = True

    return {
        "ok": True, "tool": "submit_plan",
        "summary": f"已提交 {len(normalized)} 步执行计划。",
        "data": {"steps": normalized, "step_count": len(normalized)},
    }


def run_mark_step_done(note: str, plan_state: PlanState) -> ToolOutcome:
    normalized_note = note.strip()

    if not plan_state.submitted:
        return {
            "ok": False, "tool": "mark_step_done", "error": "plan_not_submitted",
            "summary": "须先调用 submit_plan 提交计划。",
            "data": {},
        }

    if plan_state.all_steps_done:
        return {
            "ok": False, "tool": "mark_step_done", "error": "plan_already_finished",
            "summary": "所有子任务已完成。",
            "data": {},
        }

    if not normalized_note:
        return {
            "ok": False, "tool": "mark_step_done", "error": "invalid_arguments",
            "summary": "参数错误：note 不能为空。",
            "data": {},
        }

    completed_step = plan_state.current_step() or ""
    next_index = plan_state.current_index + 1
    next_step = plan_state.steps[next_index] if next_index < len(plan_state.steps) else None

    return {
        "ok": True, "tool": "mark_step_done",
        "summary": f"已完成子任务：{completed_step}",
        "data": {
            "completed_step": completed_step,
            "completed_index": plan_state.current_index,
            "note": normalized_note,
            "next_step": next_step,
            "progress": f"{next_index}/{len(plan_state.steps)}",
        },
    }


# ── 工具暴露 ──────────────────────────────────────────────


def resolve_exposed_tools(plan_state: PlanState) -> set[str]:
    if not plan_state.submitted:
        return set(SUBMIT_PLAN_TOOLS)
    return set(EXECUTE_TOOLS)


def filter_exposed_tools(
    tool_specs: list[dict], plan_state: PlanState,
) -> list[dict]:
    names = resolve_exposed_tools(plan_state)
    return [s for s in tool_specs if s.get("function", {}).get("name") in names]


def is_tool_allowed(tool_name: str, plan_state: PlanState) -> bool:
    return tool_name in resolve_exposed_tools(plan_state)


def tool_not_allowed_outcome(
    tool_name: str, plan_state: PlanState,
) -> ToolOutcome:
    allowed = sorted(resolve_exposed_tools(plan_state))

    if not plan_state.submitted:
        summary = "须先调用 submit_plan 提交至少 2 步的执行计划。"
    elif tool_name == "mark_step_done":
        summary = "mark_step_done 当前不可用。"
    else:
        summary = f"工具 {tool_name} 当前不在暴露列表中。"

    return {
        "ok": False, "tool": tool_name, "error": "tool_not_exposed",
        "summary": summary,
        "data": {"allowed_tools": allowed},
    }


def advance_plan_step(plan_state: PlanState) -> None:
    plan_state.current_index += 1


# ── 提示文案 ──────────────────────────────────────────────


def plan_nudge_message(plan_state: PlanState) -> str:
    if not plan_state.submitted:
        return (
            "[plan] 执行工具尚未开放。"
            "请先调用 submit_plan，将任务拆成 2-8 个可验证子步骤。"
        )
    current = plan_state.current_step() or ""
    return (
        f"[plan] {plan_state.progress_label()}：{current}。"
        "完成该子任务后调用 mark_step_done(note=...)。"
    )


def format_plan_log(plan_state: PlanState) -> str:
    if not plan_state.submitted:
        return "未提交计划（仅 submit_plan）"
    if plan_state.all_steps_done:
        return f"计划已完成 {len(plan_state.steps)} 步"
    current = plan_state.current_step() or ""
    return f"{plan_state.progress_label()}：{current}"


# ── Tool 实例 ─────────────────────────────────────────────

SUBMIT_PLAN = Tool(
    name="submit_plan",
    description=(
        "Submit an execution plan with 2-8 verifiable sub-steps. "
        "Must be called before any other tools become available. "
        "Each step should be a concrete, verifiable action."
    ),
    parameters={
        "type": "object",
        "properties": {
            "steps": {
                "type": "array",
                "items": {"type": "string"},
                "description": "2-8 verifiable sub-steps.",
                "minItems": 2,
                "maxItems": 8,
            },
        },
        "required": ["steps"],
        "additionalProperties": False,
    },
    handler=lambda args: {"ok": False, "tool": "submit_plan", "error": "handled_by_loop",
                          "summary": "submit_plan 须由 agent_loop 处理。", "data": {}},
)

MARK_STEP_DONE = Tool(
    name="mark_step_done",
    description=(
        "Mark the current plan step as done with a brief evidence note. "
        "Advances to the next step. Call after completing each sub-task."
    ),
    parameters={
        "type": "object",
        "properties": {
            "note": {
                "type": "string",
                "description": "Brief evidence of what was done.",
            },
        },
        "required": ["note"],
        "additionalProperties": False,
    },
    handler=lambda args: {"ok": False, "tool": "mark_step_done", "error": "handled_by_loop",
                          "summary": "mark_step_done 须由 agent_loop 处理。", "data": {}},
)
