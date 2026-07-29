"""
ReadDocs 工具

职责：定义 ReadDocs 的 Schema + 实现 read_docs_handler 具体逻辑（读取本地 docx 文件）。
"""
import os
from typing import Any, Dict

from Tools.tools_manager import Tool, ToolRegistry


# ── Schema ────────────────────────────────────────────────────────────────────

READ_DOCS_SCHEMA = {
    "type": "object",
    "properties": {
        "file_path": {
            "type": "string",
            "description": "本地 docx 文件的绝对路径，如「/Users/xxx/Documents/example.docx」",
        },
    },
    "required": ["file_path"],
}


# ── Handler ───────────────────────────────────────────────────────────────────


def read_docs_handler(params: Dict[str, Any]) -> str:
    """
    ReadDocs 工具处理函数。

    读取指定路径的 .docx 文件，提取全文文本内容返回。
    """
    file_path = params["file_path"]

    if not os.path.exists(file_path):
        return f"错误：文件不存在 — {file_path}"

    if not file_path.endswith(".docx"):
        return f"错误：不支持的文件格式，仅支持 .docx 文件"

    try:
        from docx import Document

        doc = Document(file_path)
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        content = "\n".join(paragraphs)

        if not content.strip():
            return "该文档内容为空。"

        return content

    except ImportError:
        return "错误：缺少 python-docx 库，请运行 pip install python-docx"
    except Exception as e:
        return f"读取文档时出错: {e}"


# ── 工厂函数 ──────────────────────────────────────────────────────────────────


def create_read_docs_tool() -> Tool:
    """创建 ReadDocs 工具实例。"""
    return Tool(
        name="read_docs",
        description=(
            "读取本地 .docx 文档的文本内容。"
            "当你需要查看或分析本地 Word 文档时使用此工具。"
            "传入文件的绝对路径即可获取文档全文。"
        ),
        handler=read_docs_handler,
        parameters=READ_DOCS_SCHEMA,
    )


def register_read_docs(registry: ToolRegistry) -> None:
    """将 ReadDocs 工具注册到指定的 ToolRegistry。"""
    tool = create_read_docs_tool()
    registry.register(tool)
