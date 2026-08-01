# 计划：连接 DeepSeek 大模型 + Function Calling 集成测试

## 一、概要

当前已有 **工具注册系统**（Tool/ToolRegistry）和 **Calculator 工具**，测试中使用 mock 函数替代 LLM 决策。下一步需要：

1. 连接 DeepSeek 的真实 LLM API
2. 利用 DeepSeek 的 Function Calling 能力实现 Agent 四步决策循环
3. 编写集成测试，验证真实 LLM 能够正确识别用户意图并调用工具

API Key 由用户在配置中填写，代码中留空占位。

---

## 二、当前状态分析

| 模块 | 状态 | 说明 |
|------|------|------|
| `Tools/tools_manager.py` | ✅ 已完成 | Tool/ToolResult 数据模型、ToolRegistry 管理器 |
| `Tools/calculator.py` | ✅ 已完成 | Calculator 工具 schema + handler + 注册函数 |
| `Tools/test_tools.py` | ✅ 已完成 | mock LLM 决策 + AgentLoop 模拟循环 |
| `main.py` | 空文件 | 入口文件，暂未使用 |
| `openai` 包 | ❌ 未安装 | 需要安装以调用 DeepSeek API（兼容 OpenAI 格式） |
| `.env` 配置 | ❌ 不存在 | 需要创建配置文件存放 API Key |

---

## 三、变更方案

### 3.1 安装依赖

```bash
.venv/bin/pip install openai
```

DeepSeek API 完全兼容 OpenAI 格式，直接使用 `openai` 包即可。

### 3.2 新建 `Agent/config.py`

**职责**：统一管理 DeepSeek 连接配置。

```python
# 配置项
DEEPSEEK_API_KEY = ""         # ← 用户在此填写 API Key
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-chat"
```

通过 `os.environ.get()` 支持从环境变量读取，代码中直接写空字符串占位。

### 3.3 新建 `Agent/llm_client.py`

**职责**：封装 DeepSeek Chat Completion API 调用，处理 Function Calling 请求/响应。

核心设计：

```python
class LLMClient:
    def __init__(self, api_key, base_url, model):
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model

    def chat(self, messages, tools=None):
        """调用 DeepSeek API，支持 Function Calling。"""
        ...
        return response

    def parse_response(self, response):
        """解析响应，返回统一格式的决策结果。
        
        返回格式：
            {"action": "reply", "content": "..."}          # 直接回复
            {"action": "call_tool", "tool": "...",         # 调用工具
             "params": {...}, "tool_call_id": "..."}
        """
```

**为什么这样设计**：
- 单一职责：只负责 API 通信和响应解析
- 与 Agent 解耦：Agent 只关心返回的决策结果，不关心 API 细节
- 测试友好：在测试中可 mock `LLMClient.chat()` 替换真实调用

### 3.4 新建 `Agent/agent.py`

**职责**：实现完整的 Agent 四步决策循环。

```python
class Agent:
    def __init__(self, registry: ToolRegistry, llm_client: LLMClient):
        self.registry = registry
        self.llm = llm_client
        self.messages = []      # 完整对话历史

    def run(self, user_input: str, max_loops=10) -> str:
        """
        四步循环：
        1. 接收用户输入，追加到 messages
        2. 调用 DeepSeek，传入 tool schemas → 得到决策
        3. 如果是 tool_call → 执行工具 → 追加 tool result 到 messages
        4. 将 tool result 送回 DeepSeek → 继续或返回最终回复
        """
```

**执行流程详解**：

```
用户输入 "3加5等于多少"
    ↓
Step 2: 调用 DeepSeek(messages + tools_schemas)
    ↓
DeepSeek 返回: {"tool_call": "calculator", params: {a:3, b:5, op:"add"}}
    ↓
Step 3: registry.call("calculator", {a:3, b:5, op:"add"}) → ToolResult(success=True, data=8)
    ↓
Step 4: 将 tool result 作为新消息送回 DeepSeek
    ↓
DeepSeek 返回: "计算结果为：8"
    ↓
返回给用户
```

**关键设计决策**：
- 每次 tool_call 后，将 tool result 以 `role: "tool"` 消息送回 LLM，由 LLM 决定是继续调用还是回复给用户
- 支持多轮 tool call（例如：先计算再根据结果查询其他信息）
- 设置 max_loops 防止死循环

### 3.5 新建 `Agent/__init__.py`

包初始化文件，导出 Agent 和 LLMClient。

### 3.6 新建 `Agent/test_agent.py` — 集成测试

**测试策略**：
- 使用 `pytest.mark.skipif` 在 API Key 为空时跳过测试
- 测试覆盖正常流程 + 异常流程

```python
# 检查 API Key 是否已配置
NEED_API_KEY = bool(os.environ.get("DEEPSEEK_API_KEY") or Agent.config.DEEPSEEK_API_KEY)

@pytest.mark.skipif(not NEED_API_KEY, reason="需要配置 DeepSeek API Key")
class TestAgentWithDeepSeek:
    
    def test_calculator_addition(self):
        """用户输入「3加5等于多少」
        预期: DeepSeek 应调用 calculator → 返回 8
        """
    
    def test_calculator_division(self):
        """用户输入「10除以2」
        预期: DeepSeek 应调用 calculator → 返回 5.0
        """
    
    def test_direct_reply(self):
        """用户输入「你好」
        预期: DeepSeek 应直接回复，不调用工具
        """
    
    def test_divide_by_zero(self):
        """用户输入「5除以0」
        预期: DeepSeek 调用 calculator → 除零错误 → LLM 正确回复错误信息
        """
```

### 3.7 新建 `.env`（用户自行填写）

不提交到版本控制。`.gitignore` 中已有的 `.venv/` 和 `.pytest_cache/`，需确认是否已忽略 `.env`。

---

## 四、不变的内容

| 文件 | 说明 |
|------|------|
| `Tools/tools_manager.py` | 不修改 |
| `Tools/calculator.py` | 不修改 |
| `Tools/test_tools.py` | 不修改（保留作为 mock 测试） |
| `main.py` | 暂不修改（后续可做 CLI 入口） |

---

## 五、验证步骤

1. `pytest Tools/test_tools.py -v` — 原有 mock 测试全部通过
2. 用户填写 `Agent/config.py` 中的 API Key
3. `pytest Agent/test_agent.py -v` — 集成测试通过，验证真实 DeepSeek 能正确:
   - 识别需要计算的操作并调用 calculator
   - 识别无需工具的场景直接回复
   - 处理工具执行异常并给出合理回复

---

## 六、关键假设

1. DeepSeek API 的 function calling 行为与 OpenAI 一致（已验证兼容）
2. DeepSeek 模型能正确识别中文数学运算描述（"加/减/乘/除"）
3. 用户会自行填写 API Key
4. 用户网络可以访问 `api.deepseek.com`
