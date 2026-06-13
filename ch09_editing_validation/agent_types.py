from dataclasses import dataclass
from collections.abc import Callable
from typing import Any

Message = dict[str, Any]
ToolOutcome = dict[str, Any]


@dataclass
class Tool:
    """一个工具的完整定义：schema（给模型看）+ handler（本地执行）。"""

    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[[dict[str, Any]], ToolOutcome]

    @property
    def schema(self) -> dict[str, Any]:
        """返回 OpenAI API 需要的 tool 格式。"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }
