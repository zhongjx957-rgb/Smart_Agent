# 检查清单

## SessionManager
- [x] SessionManager 能创建会话并返回唯一 session_id
- [x] SessionManager 能按 session_id 获取会话信息
- [x] SessionManager 能删除指定会话（内存 + SQLite）
- [x] SessionManager 能列出所有活跃会话
- [x] SessionManager 能追加消息到指定会话
- [x] SessionManager 能返回完整的消息列表（system prompt + 历史消息 + 当前输入）
- [x] 会话创建时自动写入 SQLite
- [x] 消息追加时自动写入 SQLite
- [x] 进程重启后能从 SQLite 自动恢复会话

## 有状态 Agent
- [x] run_agent 传入 session_id 时使用有状态会话
- [x] run_agent 不传 session_id 时保持向后兼容
- [ ] 同一会话中多轮对话，LLM 能保持上下文
- [ ] 不同会话之间消息完全隔离，不互相干扰

## FastAPI CRUD 接口
- [x] POST /api/sessions — 创建成功，返回 201
- [x] GET /api/sessions — 返回会话列表
- [x] GET /api/sessions/{id} — 返回会话详情
- [x] DELETE /api/sessions/{id} — 删除成功，返回 204
- [x] POST /api/chat — 能处理对话并返回回复
- [x] GET /api/sessions/{id}/messages — 返回消息历史

## 测试
- [x] 测试用例创建多个独立会话并验证隔离性
- [x] 测试用例验证同一会话的上下文保持
- [x] FastAPI 接口能正常启动和响应
