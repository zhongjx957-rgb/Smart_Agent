# Context 有效管理与对话压缩 Spec

## Why

当前会话仅存储简单的 `{role, content}` 消息列表，丢失了工具调用参数和结果。导致：
- 用户无法追问工具相关上下文（如"刚才计算的结果是多少？"）
- Context 无上限，token 持续增长
- 工具结果直接返回，没有 LLM 生成的自然语言回复

需要一个**基于 Turn 的上下文管理机制**，实现：
1. 每轮对话完整记录（用户输入、工具调用、工具结果、助手回复）
2. 工具调用改为两轮流程（工具结果送回 LLM → 生成自然语言回复）
3. Context 上限控制 + 基础压缩
4. 纯对话和工具对话都能正确保持上下文

## What Changes

- **SessionManager 重构**：从 `messages` 表迁移到 `turns` 表存储
- **Agent 流程变更**：工具调用改为两轮（LLM → 工具 → 送回 LLM → 回复）
- **Context 组装**：构建发往 LLM 的消息时，按 Turn 格式组织历史上下文
- **压缩逻辑**：超过 10 轮时将最早轮次压缩为摘要文本
- **API 更新**：消息历史端点返回 Turn 格式数据

## Impact

- Affected code:
  - 重构 `Agent/session_manager.py` — 换用 turns 表 + 压缩逻辑
  - 修改 `Agent/agent.py` — 两轮工具调用流程 + Context 组装
  - 修改 `api/main.py` — 端点适配新数据结构
  - 修改 `Agent/test_agent.py` — 新增"工具追问"测试

## ADDED Requirements

### Requirement: Turn 数据模型
系统 SHALL 以 Turn 为单位存储对话轮次。

```
Turn = {
    turn_index: int,              # 第几轮（从 0 开始）
    user_input: str,              # 用户输入
    tool_name: str | None,        # 调用的工具名（null = 纯对话）
    tool_arguments: str | None,   # 工具参数 JSON 字符串
    tool_result: str | None,      # 工具执行结果
    assistant_response: str,      # 助手最终回复
    is_compressed: bool,          # 是否已被压缩
    compressed_summary: str | None, # 压缩后的摘要
}
```

### Requirement: SQLite 表结构
系统 SHALL 使用以下 SQLite 表结构：

```sql
CREATE TABLE sessions (
    session_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE turns (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id      TEXT NOT NULL,
    turn_index      INTEGER NOT NULL,
    user_input      TEXT NOT NULL,
    tool_name       TEXT,
    tool_arguments  TEXT,
    tool_result     TEXT,
    assistant_response TEXT NOT NULL,
    is_compressed   INTEGER DEFAULT 0,
    compressed_summary TEXT,
    created_at      TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sessions(session_id)
);
```

#### Scenario: 存储一轮对话
- **WHEN** Agent 完成一轮对话
- **THEN** 将完整的 Turn 数据写入 SQLite turns 表

#### Scenario: 读取会话历史
- **WHEN** 需要构建 LLM 上下文
- **THEN** 按 turn_index 升序读取 turns 表，组装为 Context 消息列表

### Requirement: 两轮工具调用流程

#### Scenario: 工具调用
- **WHEN** LLM 返回 tool_calls
- **THEN** 
  1. 执行工具，得到结果
  2. 将工具结果（role="tool"）追加到 messages
  3. 再次调用 LLM（同一轮次内）
  4. LLM 返回自然语言回复

- **WHEN** LLM 直接回复（无工具调用）
- **THEN** 直接返回回复内容

### Requirement: Context 组装
系统 SHALL 按以下格式构建发往 LLM 的消息列表：

1. System prompt
2. 已压缩轮次 → 合并为一段 system 消息（摘要文本）
3. 未压缩轮次 → 逐轮展开为 user/assistant 消息
4. 当前用户输入

#### Scenario: 上下文中有工具调用
- **WHEN** 历史轮次中包含工具调用
- **THEN** 展开为该轮完整的消息序列（user → assistant(tool_calls) → tool → assistant）

### Requirement: Context 压缩
系统 SHALL 在轮次超过 N 轮时触发压缩。

#### Scenario: 触发压缩
- **WHEN** `turn_count > MAX_TURNS`（默认 10）
- **THEN** 最早的 (turn_count - MAX_TURNS) 轮标记为 `is_compressed=1`
- **AND** 将这些轮次的 user_input 和 assistant_response 合并为一段摘要文本
- **AND** 将摘要存入 `compressed_summary`

#### Scenario: 已压缩轮次的读取
- **WHEN** 读取包含已压缩轮次的会话
- **THEN** 在 Context 顶部插入一段 "历史摘要" system 消息

## MODIFIED Requirements

### Requirement: SessionManager
`SessionManager` 的存储层从 `messages` 表迁移到 `turns` 表。

- `append_message()` → 改为 `append_turn()`
- `get_messages()` → 改为 `get_turns()`
- 新增 `get_context_messages()` — 返回组装好的 LLM 消息列表
- 新增 `compress_if_needed()` — 触发压缩

### Requirement: Agent 决策循环
`run_agent` 增加 context 管理逻辑：

- 消息列表通过 `session_mgr.get_context_messages()` 获取
- 工具调用后增加第二轮 LLM 调用
- 完成后调用 `session_mgr.append_turn()` 存储

### Requirement: FastAPI 端点
`GET /api/sessions/{id}/messages` 返回 Turn 格式数据。

## REMOVED Requirements
- 旧的 `messages` 表 — 废弃，由 `turns` 表替代
- 旧的 `append_message()` / `get_messages()` — 由 Turn 版本替代
