"""SQLite 持久化。

三张表：
  messages  每个会话最近的对话（滚动窗口，只留最近 MAX_MSGS 条）
  facts     关于每个用户的长期事实（比如"养了只猫叫豆豆"）
  moments   发过的 QQ 空间说说（用于限流和去重）

注意：调用方在线程池里执行（asyncio.to_thread），而 SQLite 连接
是 check_same_thread=False 的，所以所有读写都经同一把锁串行化。
"""
import sqlite3
import threading
import time

from .config import DB_PATH

_db = sqlite3.connect(DB_PATH, check_same_thread=False)
_lock = threading.Lock()

with _lock:
    # 服务器档设置：WAL 让读写不互相阻塞，busy_timeout 避免偶发 "database is locked"
    _db.execute("PRAGMA journal_mode=WAL")
    _db.execute("PRAGMA synchronous=NORMAL")
    _db.execute("PRAGMA busy_timeout=5000")
    _db.execute("""CREATE TABLE IF NOT EXISTS messages (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        chat_key  TEXT    NOT NULL,
        role      TEXT    NOT NULL,
        content   TEXT    NOT NULL,
        ts        INTEGER NOT NULL)""")
    _db.execute("CREATE INDEX IF NOT EXISTS idx_chat ON messages(chat_key, id)")
    _db.execute("""CREATE TABLE IF NOT EXISTS facts (
        user_key TEXT    NOT NULL,
        fact     TEXT    NOT NULL,
        ts       INTEGER NOT NULL,
        PRIMARY KEY (user_key, fact))""")
    _db.execute("""CREATE TABLE IF NOT EXISTS moments (
        id      INTEGER PRIMARY KEY AUTOINCREMENT,
        content TEXT    NOT NULL,
        ts      INTEGER NOT NULL)""")
    _db.commit()


# ── messages ────────────────────────────────────────────────

def save_message(chat_key: str, role: str, content: str) -> int:
    """存一条消息，返回它的 id（调用失败时要靠这个 id 回滚）。"""
    with _lock:
        cur = _db.execute(
            "INSERT INTO messages(chat_key, role, content, ts) VALUES(?,?,?,?)",
            (chat_key, role, content, int(time.time())))
        _db.commit()
        return cur.lastrowid


def delete_message(msg_id: int) -> None:
    with _lock:
        _db.execute("DELETE FROM messages WHERE id=?", (msg_id,))
        _db.commit()


def load_history(chat_key: str, limit: int) -> list[dict]:
    """取这个会话最近的 limit 条，按时间正序返回。"""
    with _lock:
        rows = _db.execute(
            "SELECT role, content FROM messages WHERE chat_key=? ORDER BY id DESC LIMIT ?",
            (chat_key, limit)).fetchall()
    return [{"role": r, "content": c} for r, c in reversed(rows)]


def trim_history(chat_key: str, keep: int) -> None:
    """只留最近 keep 条，老的删掉（不然越存越多、越读越慢）。"""
    with _lock:
        _db.execute(
            "DELETE FROM messages WHERE chat_key=? AND id NOT IN "
            "(SELECT id FROM messages WHERE chat_key=? ORDER BY id DESC LIMIT ?)",
            (chat_key, chat_key, keep))
        _db.commit()


def stats() -> tuple[int, int]:
    """返回 (消息总数, 会话数)。"""
    with _lock:
        total = _db.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        chats = _db.execute("SELECT COUNT(DISTINCT chat_key) FROM messages").fetchone()[0]
    return total, chats


# ── facts（长期记忆）────────────────────────────────────────

def load_facts(user_key: str, limit: int = 12) -> list[str]:
    with _lock:
        rows = _db.execute(
            "SELECT fact FROM facts WHERE user_key=? ORDER BY ts DESC LIMIT ?",
            (user_key, limit)).fetchall()
    return [r[0] for r in rows]


def save_facts(user_key: str, facts: list[str]) -> int:
    if not facts:
        return 0
    now = int(time.time())
    with _lock:
        for f in facts:
            f = f.strip()
            if f:
                _db.execute(
                    "INSERT OR REPLACE INTO facts(user_key, fact, ts) VALUES(?,?,?)",
                    (user_key, f, now))
        _db.commit()
    return len(facts)


# ── moments（说说记录）──────────────────────────────────────

def last_moment_ts() -> int:
    with _lock:
        row = _db.execute("SELECT MAX(ts) FROM moments").fetchone()
    return row[0] or 0


def recent_moments(n: int = 5) -> list[str]:
    with _lock:
        rows = _db.execute(
            "SELECT content FROM moments ORDER BY id DESC LIMIT ?", (n,)).fetchall()
    return [r[0] for r in rows]


def save_moment(content: str) -> None:
    with _lock:
        _db.execute("INSERT INTO moments(content, ts) VALUES(?,?)",
                    (content, int(time.time())))
        _db.commit()
