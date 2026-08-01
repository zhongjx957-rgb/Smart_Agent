# Tasks

- [x] Task 1: Agent 新增流式生成器
  - [x] Agent/agent.py 新增 run_agent_stream() 生成器函数
  - [x] 流式调用 DeepSeek API（stream=True）
  - [x] 纯对话：收集 tokens 后 yield
  - [x] 工具调用：两轮流程，第二轮逐 token yield
  - [x] 完成后自动 append_turn() + compress_if_needed()
  - [x] 保持向后兼容（run_agent 保持不变）

- [x] Task 2: 创建 Streamlit 聊天页面
  - [x] 创建 frontend/ 目录
  - [x] 编写 frontend/chat_app.py
  - [x] 侧边栏：会话列表（新建/切换/删除）
  - [x] 聊天区域：历史消息加载
  - [x] 输入框 + 发送按钮
  - [x] 流式输出显示（打字机效果）
  - [x] 加载状态管理

- [x] Task 3: 安装依赖 + 验证
  - [x] pip install streamlit
  - [x] 导入和语法验证通过

## Task Dependencies
- [Task 2] depends on [Task 1]
