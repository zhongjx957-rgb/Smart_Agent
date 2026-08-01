# Tasks

- [x] Task 1: 实现 SessionManager 类（内存 + SQLite 持久化）
  - [x] 创建 Agent/session_manager.py
  - [x] 定义 Session 数据结构（session_id, messages, created_at, updated_at）
  - [x] 实现 create_session() → 返回唯一 session_id
  - [x] 实现 get_session(session_id) → 返回会话信息
  - [x] 实现 delete_session(session_id) → 清理会话（内存 + SQLite）
  - [x] 实现 list_sessions() → 列出所有活跃会话
  - [x] 实现 append_message(session_id, role, content) → 追加消息（内存 + SQLite）
  - [x] 实现 get_messages(session_id) → 获取完整消息列表（含 system prompt）
  - [x] SQLite 建表（sessions 表、messages 表）
  - [x] 启动时自动从 SQLite 恢复会话
  - [x] 修改/删除时自动同步 SQLite

- [x] Task 2: 修改 Agent 支持有状态会话
  - [x] 修改 Agent/agent.py 中的 run_agent 函数，增加 session_id 参数
  - [x] 集成 SessionManager：根据 session_id 获取/创建会话上下文
  - [x] 每次调用后将用户输入和助手回复追加到会话历史
  - [x] 保持向后兼容：无 session_id 时行为不变

- [x] Task 3: 基于 FastAPI 实现会话 CRUD 接口
  - [x] 创建 api/ 目录
  - [x] 编写 api/requirements.txt（fastapi, uvicorn）
  - [x] 编写 api/main.py — FastAPI 应用
  - [x] POST /api/sessions — 创建会话
  - [x] GET /api/sessions — 会话列表
  - [x] GET /api/sessions/{session_id} — 获取单个会话
  - [x] DELETE /api/sessions/{session_id} — 删除会话
  - [x] POST /api/chat — Agent 对话接口
  - [x] GET /api/sessions/{session_id}/messages — 获取消息历史

- [x] Task 4: 更新测试用例，展示会话隔离
  - [x] 修改 Agent/test_agent.py
  - [x] 创建两个独立会话，展示会话间数据不互通
  - [x] 在同一会话中连续对话，展示上下文保持
  - [x] 验证 FastAPI 接口可用性

## Task Dependencies
- [Task 2] depends on [Task 1]
- [Task 3] depends on [Task 1]
- [Task 4] depends on [Task 1]
