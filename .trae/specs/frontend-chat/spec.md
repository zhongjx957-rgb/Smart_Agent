# 前端聊天页面 Spec (Streamlit 方案)

## Why

当前 Agent 仅有 CLI 和 API 接口，缺少可视化的聊天界面。需要提供一个 Streamlit 前端页面，支持：
- 聊天对话（流式输出打字机效果）
- 侧边栏会话管理（创建、切换、删除会话）
- 会话历史查看

## What Changes

- **新建前端页面**：`frontend/chat_app.py` — Streamlit 聊天应用
- **Agent 新增流式生成器**：`Agent/agent.py` 新增 `run_agent_stream()` — 返回 token 生成器
- **依赖新增**：`streamlit` Python 包

## Architecture

```
Streamlit (chat_app.py)
  │  直接 import（不经过 FastAPI）
  ├── Agent.session_manager.SessionManager  →  SQLite
  ├── Agent.agent.run_agent_stream()        →  DeepSeek API (stream=True)
  └── st.session_state                      →  当前 session_id
```

## Impact

- Affected code:
  - 新建 `frontend/chat_app.py` — Streamlit 聊天应用
  - 修改 `Agent/agent.py` — 新增 `run_agent_stream()` 生成器函数
  - 新增 `streamlit` 依赖

## ADDED Requirements

### Requirement: 流式 Agent 接口
Agent SHALL 提供生成器形式的流式对话接口。

#### Scenario: 流式工具调用
- **WHEN** 调用 `run_agent_stream(registry, user_input, session_mgr, session_id)`
- **THEN** 返回一个生成器，逐 token yield 助手回复
- **AND** 工具调用时：先 yield 工具调用信息，再执行工具，再 yield 工具结果给 LLM
- **AND** 第二轮 LLM 调用逐 token yield 最终回复
- **AND** 完成后自动存储 Turn 到 SQLite

### Requirement: Streamlit 聊天页面
系统 SHALL 提供一个 Streamlit 聊天应用。

#### Scenario: 侧边栏会话管理
- **WHEN** 用户打开页面
- **THEN** 左侧边栏显示所有历史会话列表（按更新时间倒序）
- **AND** 顶部有"新建会话"按钮
- **AND** 每个会话项有"删除"按钮
- **AND** 点击会话项切换到该会话

#### Scenario: 聊天区域
- **WHEN** 用户选择一个会话
- **THEN** 中间区域显示该会话的历史消息
- **AND** 底部有输入框

#### Scenario: 发送消息
- **WHEN** 用户输入消息并发送
- **THEN** 用户消息立即显示在聊天区域
- **AND** 调用 `run_agent_stream()`，逐 token 显示助手回复（打字机效果）
- **AND** 完成后会话留在当前会话，侧边栏更新

#### Scenario: 加载状态
- **WHEN** Agent 正在回复
- **THEN** 输入框禁用，显示"思考中..."提示
- **AND** 回复完成后输入框重新启用

#### Scenario: 空会话
- **WHEN** 刚创建的新会话，没有消息
- **THEN** 聊天区域显示欢迎语："开始一段新的对话吧"

## MODIFIED Requirements

### Requirement: Agent 流式生成器
`Agent/agent.py` 新增 `run_agent_stream()` 函数：
- 签名：`run_agent_stream(registry, user_input, session_mgr=None, session_id=None) -> Generator[str, None, None]`
- 流式调用 DeepSeek API（`stream=True`）
- 工具调用时走两轮流程，第二轮逐 token yield
- 纯对话时直接逐 token yield
- 完成后自动调用 `append_turn()` + `compress_if_needed()`

## REMOVED Requirements
- 移除单 HTML 文件方案
- 移除 FastAPI 静态文件挂载
