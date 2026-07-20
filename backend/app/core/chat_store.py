import aiosqlite
import json
import os
import uuid
from datetime import datetime, timezone
from typing import Optional


DB_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "data", "chat_history.db")


def _get_db_path() -> str:
    db_dir = os.path.dirname(DB_PATH)
    os.makedirs(db_dir, exist_ok=True)
    return DB_PATH


async def _init_db():
    """Initialize the database and create tables if they don't exist."""
    db_path = _get_db_path()
    async with aiosqlite.connect(db_path) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT DEFAULT 'New Chat',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                sources TEXT,
                tool_calls TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
            )
        """)
        await db.execute("""
            CREATE INDEX IF NOT EXISTS idx_messages_conversation
            ON messages(conversation_id, id)
        """)
        await db.commit()


class ChatStore:
    """Persistent chat history backed by SQLite."""

    def __init__(self):
        self._initialized = False

    async def _ensure_init(self):
        if not self._initialized:
            await _init_db()
            self._initialized = True

    async def create_conversation(self, title: str = "New Chat") -> str:
        """Create a new conversation and return its ID."""
        await self._ensure_init()
        conv_id = uuid.uuid4().hex[:12]
        now = datetime.now(timezone.utc).isoformat()
        db_path = _get_db_path()
        async with aiosqlite.connect(db_path) as db:
            await db.execute(
                "INSERT INTO conversations (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (conv_id, title, now, now),
            )
            await db.commit()
        return conv_id

    async def get_conversations(self) -> list[dict]:
        """List all conversations, newest first."""
        await self._ensure_init()
        db_path = _get_db_path()
        async with aiosqlite.connect(db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT id, title, created_at, updated_at FROM conversations ORDER BY updated_at DESC"
            )
            rows = await cursor.fetchall()
        return [dict(r) for r in rows]

    async def get_conversation(self, conversation_id: str) -> Optional[dict]:
        """Get a single conversation by ID."""
        await self._ensure_init()
        db_path = _get_db_path()
        async with aiosqlite.connect(db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT id, title, created_at, updated_at FROM conversations WHERE id = ?",
                (conversation_id,),
            )
            row = await cursor.fetchone()
        return dict(row) if row else None

    async def update_title(self, conversation_id: str, title: str):
        """Update conversation title."""
        await self._ensure_init()
        now = datetime.now(timezone.utc).isoformat()
        db_path = _get_db_path()
        async with aiosqlite.connect(db_path) as db:
            await db.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                (title, now, conversation_id),
            )
            await db.commit()

    async def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        sources: Optional[list] = None,
        tool_calls: Optional[list] = None,
    ) -> int:
        """Add a message to a conversation. Returns the message row id."""
        await self._ensure_init()

        # Auto-create conversation if needed
        conv = await self.get_conversation(conversation_id)
        if conv is None:
            await self.create_conversation_with_id(conversation_id)

        now = datetime.now(timezone.utc).isoformat()
        db_path = _get_db_path()
        async with aiosqlite.connect(db_path) as db:
            cursor = await db.execute(
                """INSERT INTO messages (conversation_id, role, content, sources, tool_calls, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    conversation_id,
                    role,
                    content,
                    json.dumps(sources, ensure_ascii=False) if sources else None,
                    json.dumps(tool_calls, ensure_ascii=False) if tool_calls else None,
                    now,
                ),
            )
            # Update conversation timestamp
            await db.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (now, conversation_id),
            )
            await db.commit()
            return cursor.lastrowid

    async def create_conversation_with_id(self, conv_id: str, title: str = "New Chat"):
        """Create a conversation with a specific ID."""
        await self._ensure_init()
        now = datetime.now(timezone.utc).isoformat()
        db_path = _get_db_path()
        async with aiosqlite.connect(db_path) as db:
            await db.execute(
                "INSERT OR IGNORE INTO conversations (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (conv_id, title, now, now),
            )
            await db.commit()

    async def get_messages(self, conversation_id: str, limit: int = 100) -> list[dict]:
        """Get messages for a conversation, oldest first."""
        await self._ensure_init()
        db_path = _get_db_path()
        async with aiosqlite.connect(db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """SELECT id, conversation_id, role, content, sources, tool_calls, created_at
                   FROM messages
                   WHERE conversation_id = ?
                   ORDER BY id ASC
                   LIMIT ?""",
                (conversation_id, limit),
            )
            rows = await cursor.fetchall()

        result = []
        for r in rows:
            msg = dict(r)
            if msg["sources"]:
                msg["sources"] = json.loads(msg["sources"])
            if msg["tool_calls"]:
                msg["tool_calls"] = json.loads(msg["tool_calls"])
            result.append(msg)
        return result

    async def delete_conversation(self, conversation_id: str) -> bool:
        """Delete a conversation and all its messages."""
        await self._ensure_init()
        db_path = _get_db_path()
        async with aiosqlite.connect(db_path) as db:
            cursor = await db.execute(
                "DELETE FROM conversations WHERE id = ?", (conversation_id,)
            )
            await db.commit()
            return cursor.rowcount > 0

    async def clear_messages(self, conversation_id: str):
        """Clear all messages in a conversation but keep the conversation."""
        await self._ensure_init()
        db_path = _get_db_path()
        async with aiosqlite.connect(db_path) as db:
            await db.execute(
                "DELETE FROM messages WHERE conversation_id = ?", (conversation_id,)
            )
            now = datetime.now(timezone.utc).isoformat()
            await db.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (now, conversation_id),
            )
            await db.commit()

    async def auto_title(self, conversation_id: str, first_message: str):
        """Generate a title from the first user message."""
        title = first_message[:40] + ("..." if len(first_message) > 40 else "")
        await self.update_title(conversation_id, title)


# Global singleton
chat_store = ChatStore()
