# 检查清单

## 流式 Agent
- [x] run_agent_stream() 是生成器函数，逐 token yield
- [ ] 纯对话流式输出正常（需 DeepSeek API 运行验证）
- [ ] 工具调用两轮流程正常（需 DeepSeek API 运行验证）
- [ ] 完成后自动存储 Turn（需 DeepSeek API 运行验证）
- [x] run_agent() 保持向后兼容

## Streamlit 聊天页面
- [x] 侧边栏显示历史会话列表
- [x] 新建会话按钮可用
- [x] 切换会话正常加载历史消息
- [x] 删除会话正常
- [ ] 发送消息后流式显示回复（打字机效果）（需 DeepSeek API 运行验证）
- [ ] 输入框在回复中禁用（需 DeepSeek API 运行验证）
- [x] 空会话显示欢迎语
- [ ] 回复完成后自动更新侧边栏（需 DeepSeek API 运行验证）
