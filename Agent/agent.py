"""
Agent 决策循环 — 直接调用 DeepSeek Function Calling

支持有状态会话（传入 session_mgr + session_id 可保持对话上下文）。

流程（两轮工具调用）：
  Step 1 — 接收用户输入
  Step 2 — 调 LLM → 得到决策
  Step 3 — 如果是工具调用 → 执行工具 → 结果送回 LLM → 获取回复
  Step 4 — 如果是直接回复 → 直接返回
  Step 5 — 有状态模式：存储 Turn + 触发压缩
"""
import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional

from openai import OpenAI

from Agent.session_manager import TurnData
from Tools.tools_manager import ToolRegistry

logger = logging.getLogger(__name__)

# ── 加载 .env 文件（如存在）────────────────────────────────────────────

_env_path = Path(__file__).resolve().parent.parent / ".env"
if _env_path.exists():
    with open(_env_path) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _key, _val = _line.split("=", 1)
                os.environ.setdefault(_key.strip(), _val.strip())

# ── 配置 ──────────────────────────────────────────────────────────────────

API_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
BASE_URL = "https://api.deepseek.com"
MODEL = "deepseek-v4-flash"

# 无状态模式用的默认 system prompt
_FALLBACK_SYSTEM_PROMPT = (
    "你是一个智能助手，可以使用以下工具来回答用户的问题。\n"
    "规则：\n"
    "- 如果用户的问题涉及数字计算，使用 calculator 工具\n"
    "- 如果用户询问天气，使用 weather 工具\n"
    "- 如果用户需要读取本地文档，使用 read_docs 工具\n"
    "- 不需要工具时，直接用你的知识回答即可"
)

_client: Optional[OpenAI] = None


def _get_client() -> OpenAI:
    """延迟初始化客户端（避免无 key 时导入报错）。"""
    global _client
    if _client is None:
        _client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    return _client


# ── Agent 循环 ──────────────────────────────────────────────────────────────


def run_agent(
    registry: ToolRegistry,
    user_input: str,
    max_loops: int = 5,
    session_mgr: Any = None,
    session_id: Optional[str] = None,
) -> str:
    """
    执行 Agent 决策循环，返回最终回复。

    有状态会话流程：
      1. 从 session_mgr.get_context_messages() 获取历史
      2. 追加当前用户输入
      3. 调 LLM → 如果工具调用 → 执行 → 送回 LLM → 获取回复
      4. 存储 Turn（含工具调用信息）
      5. 触发压缩检查

    参数：
        registry:    已注册工具的 ToolRegistry
        user_input:  用户输入文本
        max_loops:   最大循环次数
        session_mgr: SessionManager 实例（传入后启用有状态会话）
        session_id:  会话 ID（传入后启用有状态会话）
    """
    client = _get_client()
    tools = registry.get_schemas()

    # ── 构建消息列表 ────────────────────────────────────────────────────
    if session_mgr and session_id and session_mgr.exists(session_id):
        # 有状态模式：从 SessionManager 获取组装好的消息
        messages = session_mgr.get_context_messages(session_id)
        messages.append({"role": "user", "content": user_input})
    else:
        # 无状态模式：使用默认 system prompt
        messages = [
            {"role": "system", "content": _FALLBACK_SYSTEM_PROMPT},
            {"role": "user", "content": user_input},
        ]

    # 记录工具调用信息（用于 Turn 存储）
    tool_name: Optional[str] = None
    tool_arguments: Optional[str] = None
    tool_result_str: Optional[str] = None

    for loop_idx in range(max_loops):
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=tools if tools else None,
            parallel_tool_calls=False,
            temperature=0,
        )
        choice = response.choices[0]
        msg = choice.message

        # LLM 要调用工具 → 执行 → 结果送回 LLM → 继续循环
        if msg.tool_calls:
            tc = msg.tool_calls[0]
            params = json.loads(tc.function.arguments)
            tool_name = tc.function.name
            tool_arguments = tc.function.arguments
            print(f"  ╭─ [第 {loop_idx + 1} 轮] LLM 决策：调用 {tool_name}")
            print(f"  │   参数: {json.dumps(params, ensure_ascii=False)}")
            if len(msg.tool_calls) > 1:
                print(f"  ⚠ 忽略额外 {len(msg.tool_calls) - 1} 个并行工具调用")

            # 执行工具
            r = asyncio.run(registry.call(tool_name, params))

            if isinstance(r.data, str):
                tool_result_str = r.data
            else:
                tool_result_str = json.dumps(r.data, ensure_ascii=False)

            print(f"  ├─ 工具结果: {tool_result_str[:80]}")

            # 将工具调用和结果追加到消息列表
            tool_call_id = tc.id
            messages.append({
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": tool_call_id,
                        "type": "function",
                        "function": {
                            "name": tool_name,
                            "arguments": tool_arguments,
                        },
                    }
                ],
            })
            messages.append({
                "role": "tool",
                "content": tool_result_str,
                "tool_call_id": tool_call_id,
            })

            # 继续下一轮，让 LLM 决定是否再调工具或直接回复
            continue

        # LLM 直接回复 → 跳出循环
        reply = msg.content or ""
        print(f"  └─ [第 {loop_idx + 1} 轮] LLM 回复: {reply[:80]}")
        break
    else:
        reply = "超出最大循环次数，已强制终止。"

    # ── 有状态模式：存储 Turn + 触发压缩 ───────────────────────────────
    if session_mgr and session_id:
        turn = TurnData(
            user_input=user_input,
            assistant_response=reply,
            tool_name=tool_name,
            tool_arguments=tool_arguments,
            tool_result=tool_result_str,
        )
        session_mgr.append_turn(session_id, turn)
        session_mgr.compress_if_needed(session_id)

    return reply


# ── 流式生成器 ─────────────────────────────────────────────────────────────


def run_agent_stream(
    registry: ToolRegistry,
    user_input: str,
    max_loops: int = 5,
    session_mgr: Any = None,
    session_id: Optional[str] = None,
) -> Generator[str, None, None]:
    """
    流式 Agent 生成器，逐 token yield 助手回复。

    用法：
        for token in run_agent_stream(registry, "你好"):
            print(token, end="", flush=True)

    参数：
        registry:    已注册工具的 ToolRegistry
        user_input:  用户输入文本
        session_mgr: SessionManager 实例（传入后启用有状态会话）
        session_id:  会话 ID
    """
    client = _get_client()
    tools = registry.get_schemas()

    # ── 构建消息列表 ────────────────────────────────────────────────────
    if session_mgr and session_id and session_mgr.exists(session_id):
        messages = session_mgr.get_context_messages(session_id)
        messages.append({"role": "user", "content": user_input})
    else:
        messages = [
            {"role": "system", "content": _FALLBACK_SYSTEM_PROMPT},
            {"role": "user", "content": user_input},
        ]

    tool_name: Optional[str] = None
    tool_arguments: Optional[str] = None
    tool_result_str: Optional[str] = None
    full_reply = ""

    for loop_idx in range(max_loops):
        # ── 流式调 LLM ──────────────────────────────────────────────
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=tools if tools else None,
            parallel_tool_calls=False,
            temperature=0,
            stream=True,
        )

        collected_tool_calls: Optional[List[Dict]] = None
        collected_content = ""

        for chunk in response:
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta is None:
                continue

            # 收集 tool_calls
            if delta.tool_calls:
                if collected_tool_calls is None:
                    collected_tool_calls = []
                for tc_delta in delta.tool_calls:
                    idx = tc_delta.index
                    while len(collected_tool_calls) <= idx:
                        collected_tool_calls.append({"id": "", "function": {"name": "", "arguments": ""}})
                    if tc_delta.id:
                        collected_tool_calls[idx]["id"] = tc_delta.id
                    if tc_delta.function:
                        if tc_delta.function.name:
                            collected_tool_calls[idx]["function"]["name"] += tc_delta.function.name
                        if tc_delta.function.arguments:
                            collected_tool_calls[idx]["function"]["arguments"] += tc_delta.function.arguments

            # 收集普通内容
            if delta.content:
                collected_content += delta.content

        # ── 判断是否调用了工具 ──────────────────────────────────────
        if collected_tool_calls:
            tc = collected_tool_calls[0]
            tool_name = tc["function"]["name"]
            tool_arguments = tc["function"]["arguments"]
            params = json.loads(tool_arguments) if tool_arguments else {}
            print(f"  ╭─ [第 {loop_idx + 1} 轮] LLM 决策：调用 {tool_name}")
            print(f"  │   参数: {json.dumps(params, ensure_ascii=False)[:80]}")

            if len(collected_tool_calls) > 1:
                print(f"  ⚠ 忽略额外 {len(collected_tool_calls) - 1} 个并行工具调用")

            # 执行工具
            r = asyncio.run(registry.call(tool_name, params))
            if isinstance(r.data, str):
                tool_result_str = r.data
            else:
                tool_result_str = json.dumps(r.data, ensure_ascii=False)
            print(f"  ├─ 工具结果: {tool_result_str[:80]}")

            # 将工具调用和结果追加到消息列表
            tool_call_id = tc["id"]
            messages.append({
                "role": "assistant",
                "content": collected_content or None,
                "tool_calls": [
                    {
                        "id": tool_call_id,
                        "type": "function",
                        "function": {
                            "name": tool_name,
                            "arguments": tool_arguments,
                        },
                    }
                ],
            })
            messages.append({
                "role": "tool",
                "content": tool_result_str,
                "tool_call_id": tool_call_id,
            })

            # 继续下一轮，让 LLM 决定是否再调工具或直接回复
            continue

        # ── LLM 直接回复 → yield 内容并跳出 ────────────────────────
        full_reply = collected_content
        if full_reply:
            yield full_reply
        print(f"  └─ [第 {loop_idx + 1} 轮] LLM 回复: {full_reply[:80]}")
        break
    else:
        full_reply = "超出最大循环次数，已强制终止。"
        yield full_reply

    # ── 有状态模式：存储 Turn + 触发压缩 ───────────────────────────────
    if session_mgr and session_id:
        turn = TurnData(
            user_input=user_input,
            assistant_response=full_reply,
            tool_name=tool_name,
            tool_arguments=tool_arguments,
            tool_result=tool_result_str,
        )
        session_mgr.append_turn(session_id, turn)
        session_mgr.compress_if_needed(session_id)
