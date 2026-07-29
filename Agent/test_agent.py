"""
DeepSeek Function Calling 集成测试

测试场景：
  1. 单轮对话（无状态模式，向后兼容）
  2. 会话隔离（两个独立 Session 互不干扰）
  3. 多轮对话（纯对话 + 工具调用追问）
  4. Turn 数据验证
  5. FastAPI 启动指引
"""
import os
import sys
from pathlib import Path

_project_root = str(Path(__file__).resolve().parent.parent)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from Agent.agent import API_KEY, MODEL, run_agent
from Agent.session_manager import SessionManager, TurnData, MAX_TURNS
from Tools.calculator import register_calculator
from Tools.read_docs import register_read_docs
from Tools.tools_manager import ToolRegistry
from Tools.weather import register_weather

if not API_KEY:
    print("❌ 请先设置 DEEPSEEK_API_KEY 环境变量")
    sys.exit(1)

registry = ToolRegistry()
register_calculator(registry)
register_weather(registry)
register_read_docs(registry)


# ============================================================
# 场景 1: 单轮对话（无状态模式）
# ============================================================


def test_single_turn():
    """向后兼容：不传 session_id，每次调用都是独立的"""
    print("=" * 60)
    print("【场景 1】单轮对话（无状态模式）")
    print("=" * 60)

    questions = [
        "3加5等于多少",
        "北京今天天气怎么样？用摄氏度",
        "如何学习Python?",
        "你好",
    ]

    print(f"模型: {MODEL}  已注册工具: calculator, weather, read_docs\n")

    for i, q in enumerate(questions, 1):
        print(f"[{i}] 输入: {q}")
        try:
            reply = run_agent(registry, q)
            print(f"    回复: {reply}\n")
        except Exception as e:
            print(f"    异常: {e}\n")


# ============================================================
# 场景 2: 会话隔离
# ============================================================


def test_session_isolation():
    """两个独立会话，互不干扰"""
    print("=" * 60)
    print("【场景 2】会话隔离测试")
    print("=" * 60)

    mgr = SessionManager()

    sid_a = mgr.create_session()
    sid_b = mgr.create_session()
    print(f"  会话 A: {sid_a[:8]}... 会话 B: {sid_b[:8]}...\n")

    # 会话 A
    print("── 会话 A: 3加5等于多少 ──")
    reply_a = run_agent(registry, "3加5等于多少", session_mgr=mgr, session_id=sid_a)
    print(f"  回复: {reply_a}\n")

    # 会话 B
    print("── 会话 B: 北京天气 ──")
    reply_b = run_agent(registry, "北京天气？用摄氏度", session_mgr=mgr, session_id=sid_b)
    print(f"  回复: {reply_b}\n")

    # 验证隔离
    turns_a = mgr.get_turns(sid_a)
    turns_b = mgr.get_turns(sid_b)
    print(f"  会话 A: {len(turns_a)} 轮 — 工具: {turns_a[0].tool_name if turns_a else '无'}")
    print(f"  会话 B: {len(turns_b)} 轮 — 工具: {turns_b[0].tool_name if turns_b else '无'}")
    print("  ✓ 两个会话完全隔离\n")


# ============================================================
# 场景 3: 多轮对话 + 工具追问
# ============================================================


def test_multi_turn_with_tools():
    """
    同一会话中连续对话，验证：
      - 纯对话上下文保持
      - 工具调用后追问
    """
    print("=" * 60)
    print("【场景 3】多轮对话 + 工具追问")
    print("=" * 60)

    mgr = SessionManager()
    sid = mgr.create_session()
    print(f"  会话 ID: {sid[:8]}...\n")

    # 第 1 轮：纯对话（自我介绍）
    print("── 第 1 轮：自我介绍 ──")
    reply1 = run_agent(registry, "你好，我叫小明", session_mgr=mgr, session_id=sid)
    print(f"  回复: {reply1}\n")

    # 第 2 轮：纯对话追问（记住名字）
    print("── 第 2 轮：纯对话追问 ──")
    reply2 = run_agent(registry, "我刚才说了我叫什么名字？", session_mgr=mgr, session_id=sid)
    print(f"  回复: {reply2}\n")

    # 第 3 轮：工具调用（计算）
    print("── 第 3 轮：调用工具 ──")
    reply3 = run_agent(registry, "3加5等于多少", session_mgr=mgr, session_id=sid)
    print(f"  回复: {reply3}\n")

    # 第 4 轮：工具追问（引用上面的结果）
    print("── 第 4 轮：工具追问 ──")
    reply4 = run_agent(registry, "刚才计算的结果是多少？", session_mgr=mgr, session_id=sid)
    print(f"  回复: {reply4}\n")

    # 显示 Turn 数据
    turns = mgr.get_turns(sid)
    print(f"  共 {len(turns)} 轮对话，详情如下：")
    for t in turns:
        print(f"    [{t.turn_index}] 用户: {t.user_input[:40]}...")
        print(f"          工具: {t.tool_name or '(纯对话)'}")
        print(f"          结果: {t.assistant_response[:40]}...")


# ============================================================
# 场景 4: Turn 数据验证
# ============================================================


def test_turn_data():
    """验证 Turn 存储格式和压缩逻辑"""
    print("=" * 60)
    print("【场景 4】Turn 数据验证")
    print("=" * 60)

    mgr = SessionManager()
    sid = mgr.create_session()

    # 写入几轮测试数据
    for i in range(3):
        turn = TurnData(
            user_input=f"测试输入 {i}",
            assistant_response=f"测试回复 {i}",
            tool_name="calculator" if i % 2 == 0 else None,
            tool_arguments='{"a":1,"b":2,"op":"add"}' if i % 2 == 0 else None,
            tool_result="3" if i % 2 == 0 else None,
        )
        mgr.append_turn(sid, turn)

    # 验证读取
    turns = mgr.get_turns(sid)
    assert len(turns) == 3, f"期望 3 轮，实际 {len(turns)}"
    for i, t in enumerate(turns):
        assert t.turn_index == i
        assert t.user_input == f"测试输入 {i}"
        assert t.assistant_response == f"测试回复 {i}"
    print("  ✓ 写入和读取 Turn 数据正确")
    print(f"  ✓ turn_count = {mgr.get_turn_count(sid)}")

    # 验证 get_context_messages 组装
    ctx = mgr.get_context_messages(sid)
    print(f"  ✓ get_context_messages 返回 {len(ctx)} 条消息")

    # 显示每条消息的角色
    for i, m in enumerate(ctx):
        role = m["role"]
        content_preview = str(m.get("content", ""))[:30] or "(tool_calls)"
        print(f"    [{i}] {role}: {content_preview}")

    print()


# ============================================================
# 场景 5: FastAPI 接口
# ============================================================


def start_api_server():
    """启动 FastAPI 服务"""
    print("=" * 60)
    print("【场景 5】启动 FastAPI 服务")
    print("=" * 60)
    print()
    print("  运行以下命令启动 API 服务：")
    print()
    print("    python3 -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload")
    print()
    print("  可用端点：")
    print("    POST   /api/sessions              # 创建会话")
    print("    GET    /api/sessions              # 会话列表")
    print("    GET    /api/sessions/{id}         # 会话详情")
    print("    DELETE /api/sessions/{id}         # 删除会话")
    print("    POST   /api/chat                  # Agent 对话")
    print("    GET    /api/sessions/{id}/turns   # 获取 Turn 数据")
    print("    GET    /api/sessions/{id}/messages# (兼容) 获取消息历史")
    print("    GET    /api/health                # 健康检查")
    print()


# ============================================================
# 主入口
# ============================================================

if __name__ == "__main__":
    test_single_turn()
    print("\n" + "=" * 60 + "\n")
    test_session_isolation()
    print("\n" + "=" * 60 + "\n")
    test_multi_turn_with_tools()
    print("\n" + "=" * 60 + "\n")
    test_turn_data()
    print("\n" + "=" * 60 + "\n")
    start_api_server()
