# Smart Agent

基于 DeepSeek Function Calling 的智能助手，支持工具调用、多轮对话、会话管理和历史记忆压缩。

---

## 运行方式

### 环境要求

- Python 3.10+
- DeepSeek API Key（设置环境变量）

```bash
export DEEPSEEK_API_KEY="sk-xxxxxx"
```

### 安装依赖

```bash
pip install -r requirements.txt
```

### 启动 Streamlit 前端

```bash
streamlit run frontend/chat_app.py
```

打开浏览器访问 `http://localhost:8501` 即可开始对话。

### 运行集成测试

```bash
python3 Agent/test_agent.py
```

测试覆盖：单轮对话、会话隔离、多轮对话 + 工具追问、Turn 数据验证。

---

## 系统设计

### 整体架构

```
┌─────────────────────────────────────────────────┐
│                  Streamlit 前端                   │
│               (frontend/chat_app.py)              │
│  ┌───────────┐  ┌────────────┐  ┌────────────┐  │
│  │ 会话侧边栏  │  │ 消息展示区   │  │ 流式输入框   │  │
│  └───────────┘  └────────────┘  └────────────┘  │
└──────────────────────┬──────────────────────────┘
                       │ 直接函数调用
                       ▼
┌──────────────────────────────────────────────────┐
│                 Agent 决策循环                     │
│               (Agent/agent.py)                    │
│                                                   │
│  for _ in range(max_loops):                       │
│    LLM 调用 → 检测到工具？→ 执行 → 结果送回 LLM    │
│                         ↓                        │
│                   直接回复 → break                 │
└──────┬──────────────────────────────┬────────────┘
       │                              │
       ▼                              ▼
┌──────────────┐          ┌──────────────────────┐
│  ToolRegistry  │          │    SessionManager     │
│ (Tools/*.py)  │          │ (Agent/session_mgr)   │
│              │          │                      │
│ • calculator │          │ ┌─────┐ ┌──────────┐ │
│ • weather    │          │ │会话A│ │会话B     │ │
│ • read_docs  │          │ └─────┘ └──────────┘ │
└──────────────┘          │ SQLite 持久化 + 压缩   │
                          └──────────────────────┘
```

### 模块职责

| 模块 | 文件 | 职责 |
|---|---|---|
| **前端** | `frontend/chat_app.py` | Streamlit 聊天界面，侧边栏会话管理，流式展示回复 |
| **Agent** | `Agent/agent.py` | LLM 决策循环（`run_agent` 非流式 + `run_agent_stream` 流式），工具调用编排 |
| **会话管理** | `Agent/session_manager.py` | 基于 Turn 的上下文管理、SQLite 持久化、历史压缩 |
| **工具注册** | `Tools/tools_manager.py` | 统一的 Tool Schema 注册和调用调度 |
| **工具** | `Tools/calculator.py` | 批量数字四则运算 |
| **工具** | `Tools/weather.py` | 城市天气查询 |
| **工具** | `Tools/read_docs.py` | 本地 docx 文档内容读取 |

### 工具注册机制

每个工具通过 `Tool` 数据模型定义（name, description, handler, parameters），由 `ToolRegistry` 统一管理。

```python
registry = ToolRegistry()
register_calculator(registry)   # 注册计算工具
register_weather(registry)      # 注册天气工具
register_read_docs(registry)    # 注册文档阅读工具
```

`ToolRegistry.get_schemas()` 返回符合 OpenAI Function Calling 格式的 Schema 列表，直接传入 LLM 的 `tools` 参数。

### Agent 决策循环

每次 LLM 调用后，Agent 按两条路径处理：

```
LLM 返回结果
    │
    ├── 路径 A：工具调用 ──→ 执行工具 → 结果送回 LLM → 继续循环
    │     (msg.tool_calls)
    │
    └── 路径 B：直接回复 ──→ 返回文本 → 跳出循环
          (msg.content)
```

**路径 A — 工具调用**：LLM 判断当前问题需要工具（如计算、天气），返回 `tool_calls`。Agent 执行工具后将结果追加到消息列表，然后再次调 LLM 获取最终回复。这一轮结束后继续循环，LLM 可再次决定是否再调工具或直接回复。

**路径 B — 直接回复**：LLM 判断不需要工具，直接返回文本内容，循环结束。

关键点：
- **工具不是必须先调** — LLM 自主判断是否需要工具，不需要的直接回答
- 循环通过 `continue` 支持连续多次工具调用（如 `9*3-99` 会依次调两次 calculator）
- 受 `max_loops` 限制（默认 5 次）

---

## Memory 的召回时机与放置方式说明

### 什么是 Memory

这里的 Memory 指 Agent 的**对话历史管理系统**，由 `SessionManager` 实现。每个会话（Session）包含多轮对话（Turn），每轮 Turn 记录用户输入、工具调用详情、助手回复。

### 存储结构

```
sessions 表                    turns 表
┌──────────────┐              ┌──────────────────────────┐
│ session_id   │──1:N──────→ │ turn_index (0, 1, 2...)  │
│ title        │              │ user_input               │
│ created_at   │              │ tool_name / arguments    │
│ updated_at   │              │ tool_result              │
└──────────────┘              │ assistant_response       │
                              │ is_compressed            │
                              │ compressed_summary       │
                              └──────────────────────────┘
```

### 召回时机

Memory 在 **每次 Agent 决策循环开始前** 被召回，位于 `SessionManager.get_context_messages()`。

```
用户输入
    │
    ▼
┌──────────────────────────────┐
│  get_context_messages()      │  ← 在此处召回 Memory
│                              │
│  1. System Prompt            │
│  2. [已压缩轮次的摘要消息]    │
│  3. 未压缩轮次的完整展开       │
│     (user → tool_call →      │
│      tool_result → assistant) │
│  4. 当前用户输入              │
└──────────┬───────────────────┘
           ▼
        调 LLM
```

具体流程：
1. 从 SQLite 读取该会话的所有 Turn（按 `turn_index` 升序）
2. 将 `is_compressed=True` 的 Turn 合并为一条 system 角色的摘要消息
3. 将 `is_compressed=False` 的 Turn 展开为完整的消息序列（含 tool_calls）
4. 在最前面插入 system prompt

### 放置方式

组装后的消息列表格式如下：

```jsonc
[
  // [0] System Prompt（固定）
  {"role": "system", "content": "你是一个智能助手..."},

  // [1] （可选）已压缩轮次的摘要
  {"role": "system", "content": "【历史摘要】\n用户问: ...\n助手回答: ..."},

  // [2..] 未压缩的完整轮次
  {"role": "user", "content": "3加5等于多少"},
  {"role": "assistant", "content": null, "tool_calls": [...]},
  {"role": "tool", "content": "8", "tool_call_id": "call_0"},
  {"role": "assistant", "content": "3 + 5 = 8"},

  // 纯对话轮次
  {"role": "user", "content": "刚才的结果是多少"},
  {"role": "assistant", "content": "刚才的结果是 8"},

  // ... 当前轮的用户输入（由 agent.py 追加）
  {"role": "user", "content": "当前问题"}
]
```

关键设计决策：
- **压缩后的历史以 system 角色放置**，而非 user/assistant，避免 LLM 将其视为"新对话"，同时保留上下文
- **未压缩轮次保持原始工具调用格式**，确保 LLM 能看到完整的工具调用链（user → tool_call → result → assistant）
- **当前输入由 agent.py 在循环外追加**，不与历史组装耦合

### 压缩时机

当某会话的 Turn 数量超过 `MAX_TURNS`（默认 10）时，在每次 `append_turn` 后触发 `compress_if_needed()`：

```
[Turn 0]  [Turn 1]  ...  [Turn 8]  [Turn 9]  [Turn 10] ← 新增
    ↓                                                  ↓
 压缩为摘要                                     保留为完整轮次
 (is_compressed=1)                             (is_compressed=0)
```

压缩策略：将最早轮次的 user_input + assistant_response 合并为文本摘要，标记 `is_compressed=1`。所有压缩后的轮次共享同一份摘要文本。
