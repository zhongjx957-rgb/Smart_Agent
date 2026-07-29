"""
会话管理器 — 基于 Turn 的上下文管理 + SQLite 持久化 + 基础压缩

数据模型：
  每轮对话（Turn）存储为一行，记录用户输入、工具调用详情、助手回复。
  超过 MAX_TURNS 轮时，最早轮次被压缩为摘要文本。
"""
import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "sessions.db"
MAX_TURNS = 10  # 超过此轮数触发压缩


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class TurnData:
    """一轮对话的完整数据"""

    def __init__(
        self,
        user_input: str,
        assistant_response: str,
        tool_name: Optional[str] = None,
        tool_arguments: Optional[str] = None,
        tool_result: Optional[str] = None,
        turn_index: int = 0,
        is_compressed: bool = False,
        compressed_summary: Optional[str] = None,
        created_at: Optional[str] = None,
    ):
        self.turn_index = turn_index
        self.user_input = user_input
        self.tool_name = tool_name
        self.tool_arguments = tool_arguments
        self.tool_result = tool_result
        self.assistant_response = assistant_response
        self.is_compressed = is_compressed
        self.compressed_summary = compressed_summary
        self.created_at = created_at or _now()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "turn_index": self.turn_index,
            "user_input": self.user_input,
            "tool_name": self.tool_name,
            "tool_arguments": self.tool_arguments,
            "tool_result": self.tool_result,
            "assistant_response": self.assistant_response,
            "is_compressed": self.is_compressed,
            "compressed_summary": self.compressed_summary,
            "created_at": self.created_at,
        }

    @staticmethod
    def from_row(row: Tuple) -> "TurnData":
        """从 SQLite row 构造"""
        return TurnData(
            user_input=row[3],
            assistant_response=row[7],
            tool_name=row[4],
            tool_arguments=row[5],
            tool_result=row[6],
            turn_index=row[2],
            is_compressed=bool(row[8]),
            compressed_summary=row[9],
            created_at=row[10],
        )


class SessionManager:
    """会话管理器（线程安全）"""

    def __init__(self, db_path: str = str(_DB_PATH)):
        self._db_path = db_path
        self._lock = threading.Lock()
        # 内存缓存: {session_id: {"created_at": str, "updated_at": str}}
        self._sessions: Dict[str, Dict[str, str]] = {}
        self._init_db()
        self._load_sessions()

    # ── 数据库初始化 ──────────────────────────────────────────────────────

    def _init_db(self) -> None:
        Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._db_path)
        try:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS turns (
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

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    timestamp TEXT NOT NULL
                );
            """)
            # 迁移：添加 title 列（兼容已有数据库）
            try:
                conn.execute("ALTER TABLE sessions ADD COLUMN title TEXT DEFAULT ''")
            except sqlite3.OperationalError:
                pass  # 列已存在
            conn.commit()
        finally:
            conn.close()

    def _load_sessions(self) -> None:
        conn = sqlite3.connect(self._db_path)
        try:
            rows = conn.execute(
                "SELECT session_id, created_at, updated_at, title FROM sessions"
            ).fetchall()
            for sid, ca, ua, title in rows:
                self._sessions[sid] = {"created_at": ca, "updated_at": ua, "title": title or ""}
        finally:
            conn.close()

    # ── 会话 CRUD ───────────────────────────────────────────────────────

    def create_session(self) -> str:
        session_id = str(uuid.uuid4())
        now = _now()
        # 默认标题取 UUID 前 8 位（首次对话后会立即被覆盖）
        default_title = session_id[:8]
        with self._lock:
            self._sessions[session_id] = {"created_at": now, "updated_at": now, "title": default_title}
            conn = sqlite3.connect(self._db_path)
            try:
                conn.execute(
                    "INSERT INTO sessions (session_id, created_at, updated_at, title) VALUES (?, ?, ?, ?)",
                    (session_id, now, now, default_title),
                )
                conn.commit()
            finally:
                conn.close()
        return session_id

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            meta = self._sessions.get(session_id)
            if not meta:
                return None
            turn_count = self.get_turn_count(session_id)
            title = meta.get("title", session_id[:8])
            return {
                "session_id": session_id,
                "title": title,
                "created_at": meta["created_at"],
                "updated_at": meta["updated_at"],
                "turn_count": turn_count,
            }

    def list_sessions(self) -> List[Dict[str, Any]]:
        with self._lock:
            results = []
            for sid, meta in self._sessions.items():
                title = meta.get("title", "")
                turn_count = self.get_turn_count(sid)

                if turn_count == 0:
                    # 0 轮会话：显示"新会话"
                    display_title = "新会话"
                elif not title or title == sid[:8]:
                    # 有对话但标题还是默认值（旧会话兼容）：取第一句话
                    first_input = self._get_first_user_input(sid)
                    display_title = first_input[:30] if first_input else sid[:8]
                else:
                    display_title = title

                results.append({
                    "session_id": sid,
                    "title": display_title,
                    "created_at": meta["created_at"],
                    "updated_at": meta["updated_at"],
                    "turn_count": turn_count,
                })
            return results

    def _get_first_user_input(self, session_id: str) -> Optional[str]:
        """查询某会话的第一条用户输入。"""
        conn = sqlite3.connect(self._db_path)
        try:
            row = conn.execute(
                "SELECT user_input FROM turns WHERE session_id = ? AND turn_index = 0",
                (session_id,),
            ).fetchone()
            return row[0] if row else None
        finally:
            conn.close()

    def delete_session(self, session_id: str) -> bool:
        with self._lock:
            if session_id not in self._sessions:
                return False
            del self._sessions[session_id]
            conn = sqlite3.connect(self._db_path)
            try:
                conn.execute("DELETE FROM turns WHERE session_id = ?", (session_id,))
                conn.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
                conn.commit()
            finally:
                conn.close()
            return True

    def exists(self, session_id: str) -> bool:
        with self._lock:
            return session_id in self._sessions

    @property
    def session_count(self) -> int:
        with self._lock:
            return len(self._sessions)

    # ── Turn 管理 ───────────────────────────────────────────────────────

    def append_turn(self, session_id: str, turn: TurnData) -> None:
        """存储一轮完整对话。"""
        now = _now()
        with self._lock:
            if session_id not in self._sessions:
                raise ValueError(f"会话不存在: {session_id}")

            # 取下一个 turn_index
            next_idx = self._get_next_turn_index(session_id)
            turn.turn_index = next_idx
            turn.created_at = now

            # 第一轮对话：用用户第一句话做标题
            if next_idx == 0 and turn.user_input.strip():
                title = turn.user_input.strip()[:30]
                self._sessions[session_id]["title"] = title

            conn = sqlite3.connect(self._db_path)
            try:
                conn.execute(
                    """INSERT INTO turns
                       (session_id, turn_index, user_input, tool_name,
                        tool_arguments, tool_result, assistant_response,
                        is_compressed, compressed_summary, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        session_id,
                        turn.turn_index,
                        turn.user_input,
                        turn.tool_name,
                        turn.tool_arguments,
                        turn.tool_result,
                        turn.assistant_response,
                        1 if turn.is_compressed else 0,
                        turn.compressed_summary,
                        turn.created_at,
                    ),
                )
                # 如果是第一轮，更新标题
                if next_idx == 0 and turn.user_input.strip():
                    title = turn.user_input.strip()[:30]
                    conn.execute(
                        "UPDATE sessions SET title = ?, updated_at = ? WHERE session_id = ?",
                        (title, now, session_id),
                    )
                else:
                    conn.execute(
                        "UPDATE sessions SET updated_at = ? WHERE session_id = ?",
                        (now, session_id),
                    )
                conn.commit()
            finally:
                conn.close()

            self._sessions[session_id]["updated_at"] = now

    def get_turns(self, session_id: str) -> List[TurnData]:
        """返回所有轮次（按 turn_index 升序）。"""
        conn = sqlite3.connect(self._db_path)
        try:
            rows = conn.execute(
                "SELECT * FROM turns WHERE session_id = ? ORDER BY turn_index ASC",
                (session_id,),
            ).fetchall()
            return [TurnData.from_row(r) for r in rows]
        finally:
            conn.close()

    def get_turn_count(self, session_id: str) -> int:
        conn = sqlite3.connect(self._db_path)
        try:
            row = conn.execute(
                "SELECT COUNT(*) FROM turns WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            return row[0] if row else 0
        finally:
            conn.close()

    def _get_next_turn_index(self, session_id: str) -> int:
        conn = sqlite3.connect(self._db_path)
        try:
            row = conn.execute(
                "SELECT MAX(turn_index) FROM turns WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            return (row[0] + 1) if row[0] is not None else 0
        finally:
            conn.close()

    # ── Context 组装 ────────────────────────────────────────────────────

    SYSTEM_PROMPT = (
        "你是一个智能助手，可以使用以下工具来回答用户的问题。\n"
        "规则：\n"
        "- 如果用户的问题涉及数字计算，使用 calculator 工具\n"
        "- 如果用户询问天气，使用 weather 工具\n"
        "- 如果用户需要读取本地文档，使用 read_docs 工具\n"
        "- 不需要工具时，直接用你的知识回答即可"
    )

    def get_context_messages(self, session_id: str) -> List[Dict[str, Any]]:
        """
        返回组装好的 LLM 消息列表。

        格式：
          [0] system prompt
          [1] (可选) 摘要消息 — 已压缩轮次的汇总
          [2..] 未压缩轮次 → 展开为 user/assistant(tool_calls)/tool/assistant
        """
        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": self.SYSTEM_PROMPT}
        ]

        turns = self.get_turns(session_id)
        compressed_turns = [t for t in turns if t.is_compressed]
        full_turns = [t for t in turns if not t.is_compressed]

        # 已压缩轮次 → 摘要消息
        if compressed_turns:
            summaries = []
            for t in compressed_turns:
                if t.compressed_summary:
                    summaries.append(t.compressed_summary)
                else:
                    summaries.append(
                        f"用户: {t.user_input[:50]} → 助手: {t.assistant_response[:50]}"
                    )
            messages.append({
                "role": "system",
                "content": "【历史摘要】\n" + "\n".join(summaries),
            })

        # 未压缩轮次 → 展开为完整消息序列
        for turn in full_turns:
            if turn.tool_name:
                # 有工具调用 → 展开为多消息
                messages.append({"role": "user", "content": turn.user_input})
                tool_call_id = f"call_{turn.turn_index}"
                messages.append({
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": tool_call_id,
                            "type": "function",
                            "function": {
                                "name": turn.tool_name,
                                "arguments": turn.tool_arguments or "{}",
                            },
                        }
                    ],
                })
                messages.append({
                    "role": "tool",
                    "content": turn.tool_result or "",
                    "tool_call_id": tool_call_id,
                })
                messages.append({
                    "role": "assistant",
                    "content": turn.assistant_response,
                })
            else:
                # 纯对话
                messages.append({"role": "user", "content": turn.user_input})
                messages.append({"role": "assistant", "content": turn.assistant_response})

        return messages

    # ── 压缩逻辑 ────────────────────────────────────────────────────────

    def compress_if_needed(self, session_id: str) -> None:
        """
        超过 MAX_TURNS 轮时压缩最早轮次。

        压缩策略：
          - 保留最近 MAX_TURNS 轮为完整状态
          - 将最早轮次的 user_input + assistant_response 合并为摘要
          - 标记 is_compressed = 1
        """
        turns = self.get_turns(session_id)
        if len(turns) <= MAX_TURNS:
            return

        # 需要压缩的轮次数
        compress_count = len(turns) - MAX_TURNS
        to_compress = turns[:compress_count]

        # 生成摘要
        summary_lines = []
        for t in to_compress:
            summary_lines.append(
                f"用户问: {t.user_input[:60]}"
            )
            if t.tool_name:
                summary_lines.append(f"  调用了 {t.tool_name} 工具，得到结果: {t.tool_result[:40] if t.tool_result else '无'}")
            summary_lines.append(f"  助手回答: {t.assistant_response[:60]}")

        summary_text = "\n".join(summary_lines)

        # 更新数据库
        with self._lock:
            conn = sqlite3.connect(self._db_path)
            try:
                for t in to_compress:
                    conn.execute(
                        """UPDATE turns SET is_compressed = 1, compressed_summary = ?
                           WHERE session_id = ? AND turn_index = ?""",
                        (summary_text, session_id, t.turn_index),
                    )
                conn.commit()
            finally:
                conn.close()

    # ── 旧接口兼容 ──────────────────────────────────────────────────────

    def append_message(self, session_id: str, role: str, content: str) -> None:
        """兼容旧接口：转为 append_turn。"""
        if role == "user":
            self._pending_user_input = content
        elif role == "assistant":
            user_input = getattr(self, "_pending_user_input", "")
            turn = TurnData(
                user_input=user_input,
                assistant_response=content,
            )
            self.append_turn(session_id, turn)

    def get_messages(self, session_id: str) -> List[Dict[str, str]]:
        """兼容旧接口：从 turns 表提取 user/assistant 消息。"""
        turns = self.get_turns(session_id)
        messages = []
        for t in turns:
            messages.append({"role": "user", "content": t.user_input})
            messages.append({"role": "assistant", "content": t.assistant_response})
        return messages

    def get_messages_with_timestamp(self, session_id: str) -> List[Dict[str, str]]:
        """兼容旧接口：返回带时间戳的 turn 格式消息。"""
        turns = self.get_turns(session_id)
        results = []
        for t in turns:
            results.append({
                "role": "user",
                "content": t.user_input,
                "timestamp": t.created_at,
            })
            results.append({
                "role": "assistant",
                "content": t.assistant_response,
                "timestamp": t.created_at,
            })
        return results
