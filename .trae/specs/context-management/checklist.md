# 检查清单

## Turn 数据模型 + SQLite
- [x] turns 表创建成功（字段：session_id, turn_index, user_input, tool_name, tool_arguments, tool_result, assistant_response, is_compressed, compressed_summary）
- [x] append_turn 正确写入一轮完整对话
- [x] get_turns 返回所有轮次（含压缩标记）
- [x] get_turn_count 返回正确轮次数

## Context 组装
- [x] 未压缩轮次展开为完整的 {user → assistant(tool_calls) → tool → assistant} 消息序列
- [x] 已压缩轮次合并为一条 system 摘要消息
- [x] 纯对话轮次（无工具）展开为 {user → assistant}

## 压缩逻辑
- [x] 超过 10 轮后触发压缩
- [x] 最早轮次被标记 is_compressed = 1
- [x] compressed_summary 正确填写
- [x] 压缩后已压缩轮次不再展开为详细消息，改用摘要

## Agent 两轮工具调用
- [ ] 工具执行结果送回 LLM 生成自然语言回复（需 DeepSeek API 运行验证）
- [ ] 纯对话不走两轮，直接返回 LLM 回复（需 DeepSeek API 运行验证）
- [ ] 完成一轮后自动存储 Turn 到 SQLite（需 DeepSeek API 运行验证）

## 上下文保持
- [ ] 纯对话多轮：LLM 能记住之前说的内容（需 DeepSeek API 运行验证）
- [ ] 带工具的多轮：LLM 能回答关于之前工具调用的问题（需 DeepSeek API 运行验证）
- [x] 无 session_mgr 时保持向后兼容

## FastAPI
- [x] GET /api/sessions/{id}/turns 返回 Turn 格式
- [x] GET /api/sessions/{id} 返回 turn_count
