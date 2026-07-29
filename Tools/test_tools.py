"""
测试：模拟 Agent 决策循环（LLM + Tool 调用）

测试流程：
    Step 1 — 接收用户输入
    Step 2 — LLM 判断：直接回复？还是调用工具？
    Step 3 — 调用工具
    Step 4 — 根据工具结果决定：继续 loop？还是返回给用户？

运行方式（项目根目录下）：
    pytest Tools/test_tools.py -v
"""
import asyncio
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

# 确保项目根目录在 sys.path 中
_project_root = str(Path(__file__).resolve().parent.parent)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

import pytest

from Tools.tools_manager import Tool, ToolResult, ToolRegistry
from Tools.calculator import register_calculator


# ── 辅助函数 ───────────────────────────────────────────────────────────────────

def _call(registry, name, params):
    """同步包装：调 async 工具调用。"""
    return asyncio.run(registry.call(name, params))


# ═══════════════════════════════════════════════════════════════════════════════
# Agent 决策循环模拟
# ═══════════════════════════════════════════════════════════════════════════════

# 模拟 LLM 的"思考"结果：是直接回复，还是调用工具
# 在实际 Agent 中，这个判断由 LLM 完成。
# 这里我们用 dict 来模拟 LLM 的输出结构。
#
# LLM 输出格式：
#   {"action": "reply",      "content": "直接回复的内容"}
#   {"action": "call_tool",  "tool": "工具名", "params": {参数}}
#
# 模拟的 Agent 循环：
#   1. 接收用户输入
#   2. 调用 mock_llm 得到 action
#   3. 如果是 call_tool → 执行工具 → 根据结果继续循环或返回
#   4. 如果是 reply → 直接返回给用户


def _extract_numbers(text: str) -> List[int]:
    """从字符串中提取所有整数（支持中文连写，如「3加5」）。"""
    return [int(m) for m in re.findall(r"-?\d+", text)]


def mock_llm_think(input_text: str, tool_schemas: List[Dict]) -> Dict[str, Any]:
    """
    模拟 LLM 决策。
    真实场景中这里会调用 LLM API，传入 user_input + tool_schemas，
    LLM 返回决定是直接回复还是调用工具。
    这里我们根据输入文本的关键词来模拟这个判断。
    """
    text = input_text.lower()

    # ── 判断是否需要调用工具 ──────────────────────────────────────────────
    if "加" in text or "add" in text:
        nums = _extract_numbers(text)
        if len(nums) >= 2:
            return {
                "action": "call_tool",
                "tool": "calculator",
                "params": {"a": nums[0], "b": nums[1], "op": "add"},
            }

    if "减" in text or "subtract" in text:
        nums = _extract_numbers(text)
        if len(nums) >= 2:
            return {
                "action": "call_tool",
                "tool": "calculator",
                "params": {"a": nums[0], "b": nums[1], "op": "subtract"},
            }

    if "乘" in text or "multiply" in text or "乘以" in text:
        nums = _extract_numbers(text)
        if len(nums) >= 2:
            return {
                "action": "call_tool",
                "tool": "calculator",
                "params": {"a": nums[0], "b": nums[1], "op": "multiply"},
            }

    if "除" in text or "divide" in text or "除以" in text:
        nums = _extract_numbers(text)
        if len(nums) >= 2:
            return {
                "action": "call_tool",
                "tool": "calculator",
                "params": {"a": nums[0], "b": nums[1], "op": "divide"},
            }

    # ── 不需要工具，直接回复 ────────────────────────────────────────────────
    return {"action": "reply", "content": f"你好！你说的是「{input_text}」，我没检测到需要计算的内容。"}


def mock_llm_decide_after_tool(
    tool_result: ToolResult,
    conversation_history: List[Dict],
) -> Dict[str, Any]:
    """
    模拟 LLM 在拿到工具结果后的二次决策。
    判断工具执行结果是否合理，决定是继续调工具还是返回给用户。
    """
    if not tool_result.success:
        # 工具调用失败，直接告知用户错误
        return {"action": "reply", "content": f"工具执行出错：{tool_result.error}"}

    # 工具调用成功，将结果组织成回复返回给用户
    return {"action": "reply", "content": f"计算结果为：{tool_result.data}"}


class AgentLoop:
    """
    简化的 Agent 循环，模拟完整的决策流程。

    真实场景中 Steps 2 和 4 都由 LLM API 完成。
    这里用 mock 函数替代，以便在无 LLM 的环境下测试循环逻辑的正确性。
    """

    def __init__(self, registry: ToolRegistry):
        self.registry = registry
        self.history: List[Dict] = []
        self.tool_schemas = registry.get_schemas()

    def run(self, user_input: str, max_loops: int = 5) -> str:
        """
        执行 Agent 循环。

        返回最终回复给用户的文本。
        """
        self.history.append({"role": "user", "content": user_input})

        for loop_idx in range(max_loops):
            # ═══ Step 2: LLM 判断 ═══
            decision = mock_llm_think(user_input, self.tool_schemas)
            self.history.append({"role": "assistant", "decision": decision})

            if decision["action"] == "reply":
                # 直接回复，结束循环
                return decision["content"]

            # ═══ Step 3: 调用工具 ═══
            tool_name = decision["tool"]
            tool_params = decision["params"]
            result = _call(self.registry, tool_name, tool_params)
            self.history.append({"role": "tool", "result": result.model_dump()})

            # ═══ Step 4: 根据工具结果决策 ═══
            follow_up = mock_llm_decide_after_tool(result, self.history)
            self.history.append({"role": "assistant", "decision": follow_up})

            if follow_up["action"] == "reply":
                return follow_up["content"]
            # 如果 LLM 决定继续调工具，就继续循环
            # （在我们的 mock 实现中，工具成功后总是直接回复，不会进到这里）

        return "超出最大循环次数，已强制终止。"


# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture
def registry():
    """创建一个带 Calculator 工具的注册中心。"""
    r = ToolRegistry()
    register_calculator(r)
    return r


# ═══════════════════════════════════════════════════════════════════════════════
# 集成测试：Agent 决策循环
# ═══════════════════════════════════════════════════════════════════════════════


class TestAgentLoop:

    # ── 工具调用场景 ──────────────────────────────────────────────────────

    def test_step_by_step_addition(self, registry):
        """
        场景：用户输入「3加5等于多少」
        流程：
            Step 1 — 接收输入
            Step 2 — LLM 判断 → 需要调 calculator(add, 3, 5)
            Step 3 — 调用工具 → 返回 8
            Step 4 — LLM 判断结果 → 回复「计算结果为：8」
        """
        agent = AgentLoop(registry)

        # Step 1: 用户输入
        user_input = "3加5等于多少"

        # Step 2: LLM 判断
        decision = mock_llm_think(user_input, registry.get_schemas())
        assert decision["action"] == "call_tool"
        assert decision["tool"] == "calculator"
        assert decision["params"] == {"a": 3, "b": 5, "op": "add"}

        # Step 3: 调用工具
        result = _call(registry, decision["tool"], decision["params"])
        assert result.success is True
        assert result.data == 8

        # Step 4: 根据结果判断
        follow_up = mock_llm_decide_after_tool(result, [])
        assert follow_up["action"] == "reply"
        assert "8" in follow_up["content"]

        # 完整循环验证
        final_reply = agent.run(user_input)
        assert final_reply == "计算结果为：8"

    def test_step_by_step_subtraction(self, registry):
        """
        场景：用户输入「10减3」
        流程同上。
        """
        agent = AgentLoop(registry)
        user_input = "10减3"

        decision = mock_llm_think(user_input, registry.get_schemas())
        assert decision["action"] == "call_tool"
        assert decision["params"] == {"a": 10, "b": 3, "op": "subtract"}

        result = _call(registry, decision["tool"], decision["params"])
        assert result.success is True
        assert result.data == 7

        follow_up = mock_llm_decide_after_tool(result, [])
        assert follow_up["action"] == "reply"
        assert "7" in follow_up["content"]

        final_reply = agent.run(user_input)
        assert final_reply == "计算结果为：7"

    def test_step_by_step_multiplication(self, registry):
        """
        场景：用户输入「4乘以7」
        流程同上。
        """
        agent = AgentLoop(registry)
        user_input = "4乘以7"

        decision = mock_llm_think(user_input, registry.get_schemas())
        assert decision["action"] == "call_tool"
        assert decision["params"] == {"a": 4, "b": 7, "op": "multiply"}

        result = _call(registry, decision["tool"], decision["params"])
        assert result.success is True
        assert result.data == 28

        final_reply = agent.run(user_input)
        assert "28" in final_reply

    def test_step_by_step_division(self, registry):
        """
        场景：用户输入「10除以2」
        流程同上。
        """
        agent = AgentLoop(registry)
        user_input = "10除以2"

        decision = mock_llm_think(user_input, registry.get_schemas())
        assert decision["action"] == "call_tool"
        assert decision["params"] == {"a": 10, "b": 2, "op": "divide"}

        result = _call(registry, decision["tool"], decision["params"])
        assert result.success is True
        assert result.data == 5.0

        final_reply = agent.run(user_input)
        assert "5.0" in final_reply

    # ── 异常场景：工具执行失败 ─────────────────────────────────────────────

    def test_step_by_step_divide_by_zero(self, registry):
        """
        场景：用户输入「5除以0」
        Step 3 调用工具 → 除零错误
        Step 4 LLM 看到失败结果 → 回复错误信息
        """
        agent = AgentLoop(registry)
        user_input = "5除以0"

        decision = mock_llm_think(user_input, registry.get_schemas())
        assert decision["params"] == {"a": 5, "b": 0, "op": "divide"}

        result = _call(registry, decision["tool"], decision["params"])
        assert result.success is False
        assert "除数不能为 0" in result.error

        follow_up = mock_llm_decide_after_tool(result, [])
        assert follow_up["action"] == "reply"
        assert "除数不能为 0" in follow_up["content"]

        final_reply = agent.run(user_input)
        assert "除数不能为 0" in final_reply

    # ── 直接回复场景（不调工具） ────────────────────────────────────────────

    def test_direct_reply_no_tool_needed(self, registry):
        """
        场景：用户输入「你好」
        Step 2 LLM 判断 → 不需要工具，直接回复
        不会进入 Step 3/4。
        """
        user_input = "你好"

        decision = mock_llm_think(user_input, registry.get_schemas())
        assert decision["action"] == "reply"
        assert "你好" in decision["content"]

        agent = AgentLoop(registry)
        final_reply = agent.run(user_input)
        assert "你好" in final_reply

    # ── 完整的 AgentLoop 测试 ─────────────────────────────────────────────

    def test_agent_loop_full_flow(self, registry):
        """验证 AgentLoop.run() 完整流程正常运行，且 history 记录了每一步。"""
        agent = AgentLoop(registry)
        reply = agent.run("3加5等于多少")

        assert reply == "计算结果为：8"
        assert len(agent.history) >= 3  # user + assistant(decide) + tool_result + assistant(reply)

        # 验证 history 记录了关键步骤
        assert agent.history[0]["role"] == "user"
        assert agent.history[1]["role"] == "assistant"
        assert agent.history[1]["decision"]["action"] == "call_tool"
        assert agent.history[2]["role"] == "tool"
        assert agent.history[3]["role"] == "assistant"
        assert agent.history[3]["decision"]["action"] == "reply"

    def test_agent_loop_direct_reply(self, registry):
        """验证直接回复场景下 history 只包含 user + assistant。"""
        agent = AgentLoop(registry)
        reply = agent.run("你好")

        assert "你好" in reply
        # 直接回复场景：只有 user 输入 + assistant 回复
        assert len(agent.history) == 2
        assert agent.history[1]["decision"]["action"] == "reply"

    def test_agent_loop_unknown_operation(self, registry):
        """
        场景：用户输入既不是计算也不是问候。
        mock_llm_think 返回直接回复。
        """
        agent = AgentLoop(registry)
        reply = agent.run("今天天气怎么样")

        assert "你好" in reply
        assert "今天天气怎么样" in reply


# ═══════════════════════════════════════════════════════════════════════════════
# 底层单元测试（保留，确保基础设施可靠）
# ═══════════════════════════════════════════════════════════════════════════════


class TestToolInfrastructure:

    def test_tool_creation(self):
        """验证 Tool 实例创建。"""
        tool = Tool(
            name="test_tool",
            description="测试工具",
            handler=lambda p: p,
            parameters={"type": "object"},
        )
        assert tool.name == "test_tool"
        assert callable(tool.handler)

    def test_tool_model_dump_excludes_handler(self):
        """验证 model_dump 不包含 handler。"""
        tool = Tool(name="t", description="t", handler=lambda p: p)
        assert "handler" not in tool.model_dump()

    def test_tool_result_success(self):
        """验证成功结果。"""
        result = ToolResult(success=True, data=42, tool_name="test")
        assert result.success is True
        assert result.data == 42

    def test_tool_result_error(self):
        """验证失败结果。"""
        result = ToolResult(success=False, error="出错了", tool_name="test")
        assert result.success is False
        assert result.error == "出错了"

    def test_register_and_list(self, registry):
        """验证注册和列出工具。"""
        names = [t.name for t in registry.list_tools()]
        assert "calculator" in names

    def test_call_nonexistent_tool(self, registry):
        """验证调用不存在工具返回错误。"""
        result = _call(registry, "nonexistent", {})
        assert result.success is False
        assert "不存在" in result.error

    def test_call_missing_required_param(self, registry):
        """验证缺少必需参数时返回校验错误。"""
        result = _call(registry, "calculator", {})
        assert result.success is False
        assert "缺少必需参数" in result.error

    def test_call_wrong_param_type(self, registry):
        """验证参数类型错误时返回校验错误。"""
        result = _call(registry, "calculator", {"a": "x", "b": 1, "op": "add"})
        assert result.success is False
        assert "类型错误" in result.error

    def test_get_schemas(self, registry):
        """验证 get_schemas 输出正确的 LLM 格式。"""
        schemas = registry.get_schemas()
        assert len(schemas) >= 1
        calculator_schema = next(s for s in schemas if s["function"]["name"] == "calculator")
        assert calculator_schema["type"] == "function"
        assert "parameters" in calculator_schema["function"]
