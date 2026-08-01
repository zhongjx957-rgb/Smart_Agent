# Session 会话隔离管理 Spec

## Why

当前 vibe_agent 的 `run_agent` 函数是无状态的——每次调用都创建全新的 messages 列表，无法维持多轮对话的上下文，且多个调用之间互相隔离。EchoMind 使用 Redis + ChromaDB 的三级记忆架构来实现会话管理，但对于本项目的题设场景（单机评测/测试）来说过于重量级。

需要一个**轻量、零外部依赖**的 Session 管理机制，实现：
1. 多轮对话的上下文保持
2. 多个会话之间的完全隔离
3. 支持会话的创建、复用、清理

## What Changes

- 新增 `SessionManager` 类，基于内存 dict + SQLite 持久化管理多个会话
- 每个 Session 包含唯一 `session_id`（UUID）和独立的消息历史列表
- 迁移 `run_agent` 为有状态版本：接收 `session_id`，内部维护每个会话的 messages
- 提供会话 CRUD 接口：create、get、delete、list
- **基于 FastAPI 实现 RESTful CRUD 接口**，为后续前端交互页面做准备
- SQLite 持久化（会话创建/消息追加时自动写入，启动时自动恢复）
- 更新 test_agent.py 展示多会话隔离场景

## Impact

- Affected specs: 工具注册与调用、Agent 决策循环
- Affected code:
  - 新建 `Agent/session_manager.py` — SessionManager 实现（含 SQLite 持久化）
  - 修改 `Agent/agent.py` — run_agent 增加 session 参数
  - 新建 `api/main.py` — FastAPI 应用，暴露会话 CRUD 接口
  - 新建 `api/requirements.txt` — FastAPI 依赖
  - 修改 `Agent/test_agent.py` — 展示多会话并发隔离

## ADDED Requirements

### Requirement: Session 会话管理
系统 SHALL 提供一个 SessionManager 来管理多个独立会话。

#### Scenario: 创建新会话
- **WHEN** 调用 `create_session()`
- **THEN** 返回唯一的 `session_id`（UUID 格式），系统初始化该会话的空消息历史

#### Scenario: 在同一会话中多轮对话
- **WHEN** 在同一个 `session_id` 上连续调用 `run_agent`
- **THEN** 每条用户消息和助手回复都追加到该会话的消息历史中，LLM 能引用前文

#### Scenario: 会话间隔离
- **WHEN** 在 session A 和 session B 中分别进行对话
- **THEN** A 的消息不会出现在 B 的上下文中，反之亦然

#### Scenario: 获取会话信息
- **WHEN** 调用 `get_session(session_id)`
- **THEN** 返回会话的元数据和消息数量

#### Scenario: 删除会话
- **WHEN** 调用 `delete_session(session_id)`
- **THEN** 该会话的所有数据被清理

#### Scenario: 列出所有会话
- **WHEN** 调用 `list_sessions()`
- **THEN** 返回所有活跃会话的 ID 列表

#### Scenario: 会话持久化（SQLite）
- **WHEN** 创建新会话或追加消息
- **THEN** 自动写入 SQLite 数据库，进程重启后可恢复
- **WHEN** 启动 SessionManager
- **THEN** 自动从 SQLite 加载已有会话到内存

### Requirement: FastAPI RESTful 接口
系统 SHALL 提供基于 FastAPI 的 RESTful API，管理会话的 CRUD 操作。

#### Scenario: 创建会话
- **WHEN** `POST /api/sessions`
- **THEN** 返回 `{"session_id": "uuid"}` 和 HTTP 201

#### Scenario: 获取会话列表
- **WHEN** `GET /api/sessions`
- **THEN** 返回所有活跃会话的 ID 和消息数量列表

#### Scenario: 获取单个会话
- **WHEN** `GET /api/sessions/{session_id}`
- **THEN** 返回会话详情（ID、创建时间、消息数量、最后更新时间）

#### Scenario: 删除会话
- **WHEN** `DELETE /api/sessions/{session_id}`
- **THEN** 删除该会话，返回 HTTP 204

#### Scenario: Agent 对话接口
- **WHEN** `POST /api/chat` 传入 `{"session_id": "...", "message": "你好"}`
- **THEN** Agent 处理消息，追加到会话历史，返回助手回复

#### Scenario: 获取会话消息历史
- **WHEN** `GET /api/sessions/{session_id}/messages`
- **THEN** 返回该会话的所有消息列表（角色 + 内容 + 时间戳）

### Requirement: 有状态 Agent
`run_agent` SHALL 支持传入 `session_id` 在有状态的会话上下文中运行。

#### Scenario: 会话中第一次调用
- **WHEN** `run_agent` 收到用户输入和新的 `session_id`
- **THEN** 该会话的消息历史初始为 system message + 当前用户输入

#### Scenario: 会话中后续调用
- **WHEN** `run_agent` 收到用户输入和已有 `session_id`
- **THEN** 历史消息（包括之前的工具调用结果）被保留在上下文中

## MODIFIED Requirements

### Requirement: Agent 决策循环
`run_agent` 的函数签名从 `(registry, user_input)` 扩展为 `(registry, user_input, session_id=None)`。

- 若未传入 `session_id`，行为保持向后兼容（无状态模式）
- 若传入 `session_id`，则使用 SessionManager 管理该会话的消息历史

## REMOVED Requirements
无。
