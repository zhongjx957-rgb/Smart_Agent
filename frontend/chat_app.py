"""
Streamlit 聊天应用 — 流式对话 + 侧边栏会话管理

运行：
    streamlit run frontend/chat_app.py
"""
import os
import sys
from pathlib import Path

# ── 路径引导 ──────────────────────────────────────────────────────────
_project_root = str(Path(__file__).resolve().parent.parent)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

import streamlit as st

from Agent.agent import run_agent_stream
from Agent.session_manager import SessionManager
from Tools.calculator import register_calculator
from Tools.read_docs import register_read_docs
from Tools.tools_manager import ToolRegistry
from Tools.weather import register_weather

# ── 页面配置 ─────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Smart Agent Chat",
    page_icon="💬",
    layout="wide",
)

# ── 会话状态初始化 ───────────────────────────────────────────────────


def init_session_state():
    """初始化 Streamlit 会话状态中的全局对象。"""
    if "session_mgr" not in st.session_state:
        st.session_state.session_mgr = SessionManager()
    if "registry" not in st.session_state:
        registry = ToolRegistry()
        register_calculator(registry)
        register_weather(registry)
        register_read_docs(registry)
        st.session_state.registry = registry
    if "current_session_id" not in st.session_state:
        # 默认选中第一个会话，没有则创建一个
        sessions = st.session_state.session_mgr.list_sessions()
        if sessions:
            st.session_state.current_session_id = sessions[0]["session_id"]
        else:
            sid = st.session_state.session_mgr.create_session()
            st.session_state.current_session_id = sid
    if "input_disabled" not in st.session_state:
        st.session_state.input_disabled = False


init_session_state()

session_mgr = st.session_state.session_mgr
registry = st.session_state.registry

# ── 侧边栏：会话管理 ────────────────────────────────────────────────

with st.sidebar:
    st.title("💬 Smart Agent")

    # 新建会话按钮
    if st.button("＋ 新建会话", use_container_width=True, type="primary"):
        new_sid = session_mgr.create_session()
        st.session_state.current_session_id = new_sid
        st.rerun()

    st.divider()

    # 会话列表
    st.subheader("会话历史")
    sessions = session_mgr.list_sessions()
    # 按 updated_at 倒序
    sessions.sort(key=lambda s: s["updated_at"], reverse=True)

    if not sessions:
        st.caption("暂无会话，点击上方新建")
    else:
        for s in sessions:
            sid = s["session_id"]
            title = s.get("title", sid[:8])
            turn_count = s.get("turn_count", 0)
            is_active = sid == st.session_state.current_session_id

            col1, col2 = st.columns([0.85, 0.15])
            with col1:
                label = f"{title} ({turn_count}轮)"
                if is_active:
                    st.markdown(f"**▶ {label}**")
                elif st.button(label, key=f"sel_{sid}", use_container_width=True):
                    st.session_state.current_session_id = sid
                    st.rerun()
            with col2:
                if st.button("🗑", key=f"del_{sid}", help="删除会话"):
                    session_mgr.delete_session(sid)
                    # 如果删除的是当前会话，切换到第一个可用会话
                    if sid == st.session_state.current_session_id:
                        remaining = session_mgr.list_sessions()
                        if remaining:
                            st.session_state.current_session_id = remaining[0]["session_id"]
                        else:
                            new_sid = session_mgr.create_session()
                            st.session_state.current_session_id = new_sid
                    st.rerun()

    st.divider()

# ── 主区域：聊天 ────────────────────────────────────────────────────

current_sid = st.session_state.current_session_id

# 标题
st.title("💬 对话")

# 如果当前会话不存在（例如被其他人删了），自动创建
if not session_mgr.exists(current_sid):
    current_sid = session_mgr.create_session()
    st.session_state.current_session_id = current_sid

# 加载当前会话的消息
turns = session_mgr.get_turns(current_sid)

# 显示历史消息
if not turns:
    st.info("开始一段新的对话吧 👋")
else:
    for turn in turns:
        # 用户消息
        with st.chat_message("user"):
            st.markdown(turn.user_input)

        # 助手消息
        with st.chat_message("assistant"):
            st.markdown(turn.assistant_response)
            # 如果是工具调用，显示一个小标签
            if turn.tool_name:
                st.caption(f"⚙️ 调用了 {turn.tool_name}")

# ── 输入框 ──────────────────────────────────────────────────────────

if prompt := st.chat_input(
    "输入消息...",
    disabled=st.session_state.input_disabled,
    key="chat_input",
):
    # 显示用户消息
    with st.chat_message("user"):
        st.markdown(prompt)

    # 显示助手回复（流式）
    with st.chat_message("assistant"):
        placeholder = st.empty()
        status_text = st.empty()

        # 显示"思考中..."提示
        status_text.caption("🤔 思考中...")
        st.session_state.input_disabled = True

        try:
            full_response = ""
            stream = run_agent_stream(
                registry=registry,
                user_input=prompt,
                session_mgr=session_mgr,
                session_id=current_sid,
            )
            for token in stream:
                full_response += token
                placeholder.markdown(full_response + "▌")

            # 移除光标
            placeholder.markdown(full_response)
            status_text.empty()

        except Exception as e:
            placeholder.error(f"发生错误: {e}")
        finally:
            st.session_state.input_disabled = False

    # 刷新页面以更新侧边栏轮次计数
    st.rerun()
