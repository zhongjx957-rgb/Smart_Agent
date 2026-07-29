"""
Calculator 工具

职责：定义 Calculator 的 Schema + 实现 calculator_handler 具体逻辑。
支持两个及以上数字的批量四则运算。
"""
from typing import Any, Dict

from Tools.tools_manager import Tool, ToolRegistry


# ── Schema ────────────────────────────────────────────────────────────────────

CALCULATOR_SCHEMA = {
    "type": "object",
    "properties": {
        "numbers": {
            "type": "array",
            "items": {"type": "number"},
            "description": "要计算的数字列表，支持两个及以上数字，如 [1, 2, 3]",
        },
        "op": {
            "type": "string",
            "enum": ["add", "subtract", "multiply", "divide"],
            "description": "运算符：add=加, subtract=依次减, multiply=乘, divide=依次除",
        },
    },
    "required": ["numbers", "op"],
}


# ── Handler ───────────────────────────────────────────────────────────────────


def calculator_handler(params: Dict[str, Any]) -> Any:
    """
    Calculator 工具处理函数。

    支持四则运算，可处理两个及以上数字：
      - add:      全部数字相加
      - subtract: 第一个数依次减去后面的数
      - multiply: 全部数字相乘
      - divide:   第一个数依次除以后面的数

    向后兼容：兼容旧版 (a, b, op) 调用格式。
    """
    try:
        numbers = params.get("numbers")
        op = params["op"]

        # 向后兼容：兼容旧版 a, b 传参
        if numbers is None and "a" in params and "b" in params:
            numbers = [params["a"], params["b"]]

        if not isinstance(numbers, list) or len(numbers) < 2:
            return "抱歉，请至少提供两个数字进行计算（支持参数格式：numbers=[n1, n2, ...] 或 a=, b=）。"

        if op == "add":
            return sum(numbers)

        if op == "multiply":
            result = 1
            for n in numbers:
                result *= n
            return result

        if op == "subtract":
            result = numbers[0]
            for n in numbers[1:]:
                result -= n
            return result

        if op == "divide":
            result = numbers[0]
            for n in numbers[1:]:
                if n == 0:
                    return "抱歉，除数不能为 0。"
                result /= n
            return result

        return f"抱歉，不支持的运算符: {op}（仅支持 add, subtract, multiply, divide）"

    except (TypeError, ValueError) as e:
        return f"抱歉，计算参数有误: {e}"
    except Exception as e:
        return f"抱歉，计算时发生未知错误: {e}"


# ── 工厂函数 ──────────────────────────────────────────────────────────────────


def create_calculator_tool() -> Tool:
    """创建 Calculator 工具实例。"""
    return Tool(
        name="calculator",
        description=(
            "执行基本四则运算（加、减、乘、除），支持两个及以上数字的批量计算。"
            "重要：任何数字运算都必须使用此工具，不得自行计算。"
            "即使是很简单的运算（如 1+1）也必须调用此工具。"
        ),
        handler=calculator_handler,
        parameters=CALCULATOR_SCHEMA,
    )


def register_calculator(registry: ToolRegistry) -> None:
    """将 Calculator 工具注册到指定的 ToolRegistry。"""
    tool = create_calculator_tool()
    registry.register(tool)
