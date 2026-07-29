"""
工具注册与调用管理器

职责：定义 Tool/ToolResult 数据模型 + ToolRegistry 管理器（注册、调用、校验、schema 导出）
"""
import asyncio
import logging
from typing import Any, Callable, Dict, List, Optional

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


# ── 数据模型 ──────────────────────────────────────────────────────────────────


class Tool(BaseModel):
    """工具定义模型"""

    name: str                                  # 工具名称（唯一标识）
    description: str                           # 工具描述（给 LLM 看）
    handler: Callable = Field(exclude=True)    # 处理函数 async (params) -> Any
    parameters: Dict[str, Any] = Field(default_factory=dict)  # JSON Schema（参数定义）


class ToolResult(BaseModel):
    """工具调用结果"""

    success: bool
    data: Any = None
    error: Optional[str] = None
    tool_name: str = ""


# ── 工具管理器 ────────────────────────────────────────────────────────────────


class ToolRegistry:
    """工具注册中心，管理工具的注册、调用与参数校验。"""

    def __init__(self):
        self._tools: Dict[str, Tool] = {}

    # ── 注册 / 注销 ───────────────────────────────────────────────────────────

    def register(self, tool: Tool) -> None:
        """注册一个工具。"""
        self._tools[tool.name] = tool
        logger.info(f"注册工具: {tool.name}")

    def unregister(self, name: str) -> None:
        """注销一个工具。"""
        self._tools.pop(name, None)
        logger.info(f"注销工具: {name}")

    def get_tool(self, name: str) -> Optional[Tool]:
        """按名称获取工具。"""
        return self._tools.get(name)

    def list_tools(self) -> List[Tool]:
        """返回所有已注册的工具列表。"""
        return list(self._tools.values())

    # ── 调用 ──────────────────────────────────────────────────────────────────

    async def call(self, name: str, params: Dict[str, Any]) -> ToolResult:
        """
        调用指定工具。

        执行链路：工具存在检查 → 参数校验 → 执行 handler → 返回结果
        """
        tool = self._tools.get(name)
        if not tool:
            return ToolResult(
                success=False,
                data=None,
                tool_name=name,
                error=f"工具不存在: {name}",
            )

        # 参数校验
        try:
            self._validate_params(tool, params)
        except ValueError as e:
            return ToolResult(
                success=False,
                data=None,
                tool_name=name,
                error=str(e),
            )

        # 执行 handler
        try:
            result = tool.handler(params)
            # 支持同步和异步 handler
            if asyncio.iscoroutine(result):
                result = await result
            return ToolResult(success=True, data=result, tool_name=name)
        except Exception as e:
            logger.error(f"工具执行异常: {name} — {e}")
            return ToolResult(
                success=False,
                data=None,
                tool_name=name,
                error=f"执行异常: {e}",
            )

    # ── Schema 导出 ───────────────────────────────────────────────────────────

    def get_schemas(self) -> List[Dict[str, Any]]:
        """
        导出所有工具 Schema，格式兼容 OpenAI/Anthropic Tool Use。
        返回类似:
        [
            {
                "type": "function",
                "function": {
                    "name": "...",
                    "description": "...",
                    "parameters": { ... }
                }
            }
        ]
        """
        schemas = []
        for tool in self._tools.values():
            schemas.append(
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.parameters,
                    },
                }
            )
        return schemas

    # ── 参数校验 ──────────────────────────────────────────────────────────────

    _TYPE_MAP: Dict[str, type] = {
        "string": str,
        "number": (int, float),
        "integer": int,
        "boolean": bool,
        "array": list,
        "object": dict,
    }

    def _validate_params(self, tool: Tool, params: Dict[str, Any]) -> None:
        """根据 JSON Schema 校验参数，不合法时抛出 ValueError。"""
        schema = tool.parameters
        required = schema.get("required", [])
        properties = schema.get("properties", {})

        # 检查必需参数
        for field in required:
            if field not in params:
                raise ValueError(f"工具 {tool.name} 缺少必需参数: {field}")

        # 检查参数类型
        for key, value in params.items():
            if key in properties:
                expected_type = properties[key].get("type")
                if expected_type and expected_type in self._TYPE_MAP:
                    if not isinstance(value, self._TYPE_MAP[expected_type]):
                        raise ValueError(
                            f"工具 {tool.name} 参数 {key} 类型错误: "
                            f"期望 {expected_type}，实际 {type(value).__name__}"
                        )
