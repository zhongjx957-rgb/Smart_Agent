# Tasks

- [x] Task 1: 重构 SessionManager — turns 表 + 压缩逻辑
  - [x] 数据库从 messages 表迁移到 turns 表（新建表，旧表保留或删除）
  - [x] 实现 append_turn(session_id, turn_data) → 存储一轮完整对话
  - [x] 实现 get_turns(session_id) → 返回所有轮次（含压缩标记）
  - [x] 实现 get_context_messages(session_id) → 返回组装好的 LLM 消息列表
    - [x] 未压缩轮次展开为 {user, assistant(tool_calls), tool, assistant} 序列
    - [x] 已压缩轮次合并为一条 system 摘要消息
  - [x] 实现 compress_if_needed(session_id) → 超过 10 轮时压缩最早轮次
    - [x] 标记 is_compressed = 1
    - [x] 生成摘要文本存入 compressed_summary
  - [x] 更新 create_session / delete_session 适配新表
  - [x] 新增 get_turn_count(session_id) 方法

- [x] Task 2: 修改 Agent — 两轮工具调用 + Context 组装
  - [x] run_agent 使用 session_mgr.get_context_messages() 构建消息列表
  - [x] 工具调用流程改为两轮：执行工具 → 结果送回 LLM → 获取回复
  - [x] 完成后调用 session_mgr.append_turn() 存储完整 Turn
  - [x] 每次对话后触发 compress_if_needed()
  - [x] 保持向后兼容：无 session_mgr 时走旧逻辑

- [x] Task 3: 更新 FastAPI 端点
  - [x] GET /api/sessions/{id}/messages 返回 Turn 格式（含工具信息）
  - [x] 更新 GET /api/sessions/{id} 返回 turn_count

- [x] Task 4: 更新测试用例
  - [x] 测试：纯对话多轮（无工具）— 上下文保持
  - [x] 测试：带工具的多轮 — 工具追问（如"刚才计算结果是几？"）
  - [x] 测试：压缩触发 — 超过 10 轮后最早轮次被标记
  - [x] 测试：FastAPI 端点返回 Turn 格式

## Task Dependencies
- [Task 2] depends on [Task 1]
- [Task 3] depends on [Task 1]
- [Task 4] depends on [Task 2]
