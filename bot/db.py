import json
import os
from datetime import datetime, timezone

import aiosqlite

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,           -- Telegram user id
    username TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pending_files (  -- файли, надіслані до натискання «Готово»
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    file_id TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS materials (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    summary_json TEXT NOT NULL,       -- {title, topics:[{name, summary, facts[]}]}
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    material_id INTEGER NOT NULL REFERENCES materials(id),
    topic TEXT NOT NULL,
    text TEXT NOT NULL,
    options_json TEXT NOT NULL,       -- ["...", "...", "...", "..."]
    correct_index INTEGER NOT NULL,
    explanation TEXT NOT NULL,
    misconceptions_json TEXT NOT NULL -- {"1": "чому в це вірять", ...}
);
CREATE TABLE IF NOT EXISTS rounds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    material_id INTEGER NOT NULL REFERENCES materials(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    number INTEGER NOT NULL,
    question_ids_json TEXT NOT NULL,
    position INTEGER NOT NULL DEFAULT 0,
    started_at TEXT NOT NULL,
    finished_at TEXT
);
CREATE TABLE IF NOT EXISTS answers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    round_id INTEGER NOT NULL REFERENCES rounds(id),
    question_id INTEGER NOT NULL REFERENCES questions(id),
    confidence TEXT,                  -- sure / guess / dont_know
    chosen_index INTEGER,
    is_correct INTEGER,
    zone TEXT,                        -- solid / illusion / gap / lucky
    answered_at TEXT,
    UNIQUE(round_id, question_id)
);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class DB:
    def __init__(self, path: str = DB_PATH):
        self.path = path
        self.conn: aiosqlite.Connection | None = None

    async def connect(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        self.conn = await aiosqlite.connect(self.path)
        self.conn.row_factory = aiosqlite.Row
        await self.conn.execute("PRAGMA foreign_keys = ON")
        await self.conn.executescript(SCHEMA)
        await self.conn.commit()

    async def close(self):
        if self.conn:
            await self.conn.close()

    # --- users / uploads ---
    async def ensure_user(self, user_id: int, username: str | None):
        await self.conn.execute(
            "INSERT OR IGNORE INTO users(id, username, created_at) VALUES (?,?,?)",
            (user_id, username, now()),
        )
        await self.conn.commit()

    async def add_pending(self, user_id: int, file_id: str, mime: str) -> int:
        await self.conn.execute(
            "INSERT INTO pending_files(user_id, file_id, mime_type, created_at) VALUES (?,?,?,?)",
            (user_id, file_id, mime, now()),
        )
        await self.conn.commit()
        cur = await self.conn.execute("SELECT COUNT(*) FROM pending_files WHERE user_id=?", (user_id,))
        return (await cur.fetchone())[0]

    async def pop_pending(self, user_id: int) -> list[dict]:
        cur = await self.conn.execute(
            "SELECT file_id, mime_type FROM pending_files WHERE user_id=? ORDER BY id", (user_id,)
        )
        rows = [dict(r) for r in await cur.fetchall()]
        await self.conn.execute("DELETE FROM pending_files WHERE user_id=?", (user_id,))
        await self.conn.commit()
        return rows

    async def clear_pending(self, user_id: int):
        await self.conn.execute("DELETE FROM pending_files WHERE user_id=?", (user_id,))
        await self.conn.commit()

    # --- materials / questions ---
    async def add_material(self, user_id: int, summary: dict) -> int:
        cur = await self.conn.execute(
            "INSERT INTO materials(user_id, title, summary_json, created_at) VALUES (?,?,?,?)",
            (user_id, summary["title"], json.dumps(summary, ensure_ascii=False), now()),
        )
        await self.conn.commit()
        return cur.lastrowid

    async def get_material(self, material_id: int) -> dict | None:
        cur = await self.conn.execute("SELECT * FROM materials WHERE id=?", (material_id,))
        row = await cur.fetchone()
        if not row:
            return None
        d = dict(row)
        d["summary"] = json.loads(d.pop("summary_json"))
        return d

    async def add_questions(self, material_id: int, questions: list[dict]) -> list[int]:
        ids = []
        for q in questions:
            cur = await self.conn.execute(
                "INSERT INTO questions(material_id, topic, text, options_json, correct_index,"
                " explanation, misconceptions_json) VALUES (?,?,?,?,?,?,?)",
                (
                    material_id, q["topic"], q["text"],
                    json.dumps(q["options"], ensure_ascii=False), q["correct_index"],
                    q["explanation"], json.dumps(q["misconceptions"], ensure_ascii=False),
                ),
            )
            ids.append(cur.lastrowid)
        await self.conn.commit()
        return ids

    async def get_question(self, qid: int) -> dict:
        cur = await self.conn.execute("SELECT * FROM questions WHERE id=?", (qid,))
        d = dict(await cur.fetchone())
        d["options"] = json.loads(d.pop("options_json"))
        d["misconceptions"] = json.loads(d.pop("misconceptions_json"))
        return d

    # --- rounds / answers ---
    async def start_round(self, material_id: int, user_id: int, qids: list[int]) -> int:
        cur = await self.conn.execute(
            "SELECT COUNT(*) FROM rounds WHERE material_id=? AND user_id=?", (material_id, user_id)
        )
        number = (await cur.fetchone())[0] + 1
        cur = await self.conn.execute(
            "INSERT INTO rounds(material_id, user_id, number, question_ids_json, started_at)"
            " VALUES (?,?,?,?,?)",
            (material_id, user_id, number, json.dumps(qids), now()),
        )
        await self.conn.commit()
        return cur.lastrowid

    async def get_round(self, round_id: int) -> dict:
        cur = await self.conn.execute("SELECT * FROM rounds WHERE id=?", (round_id,))
        d = dict(await cur.fetchone())
        d["question_ids"] = json.loads(d.pop("question_ids_json"))
        return d

    async def set_confidence(self, round_id: int, qid: int, confidence: str):
        await self.conn.execute(
            "INSERT INTO answers(round_id, question_id, confidence) VALUES (?,?,?)"
            " ON CONFLICT(round_id, question_id) DO UPDATE SET confidence=excluded.confidence"
            " WHERE answers.chosen_index IS NULL",
            (round_id, qid, confidence),
        )
        await self.conn.commit()

    async def get_answer(self, round_id: int, qid: int) -> dict | None:
        cur = await self.conn.execute(
            "SELECT * FROM answers WHERE round_id=? AND question_id=?", (round_id, qid)
        )
        row = await cur.fetchone()
        return dict(row) if row else None

    async def save_answer(self, round_id: int, qid: int, chosen: int, correct: bool, zone: str):
        await self.conn.execute(
            "UPDATE answers SET chosen_index=?, is_correct=?, zone=?, answered_at=?"
            " WHERE round_id=? AND question_id=?",
            (chosen, int(correct), zone, now(), round_id, qid),
        )
        await self.conn.execute("UPDATE rounds SET position=position+1 WHERE id=?", (round_id,))
        await self.conn.commit()

    async def finish_round(self, round_id: int):
        await self.conn.execute("UPDATE rounds SET finished_at=? WHERE id=?", (now(), round_id))
        await self.conn.commit()

    async def round_answers(self, round_id: int) -> list[dict]:
        cur = await self.conn.execute(
            "SELECT a.*, q.topic, q.text FROM answers a JOIN questions q ON q.id=a.question_id"
            " WHERE a.round_id=? AND a.chosen_index IS NOT NULL ORDER BY a.id",
            (round_id,),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def latest_material(self, user_id: int) -> dict | None:
        cur = await self.conn.execute(
            "SELECT id FROM materials WHERE user_id=? ORDER BY id DESC LIMIT 1", (user_id,)
        )
        row = await cur.fetchone()
        return await self.get_material(row[0]) if row else None

    # --- для Mini App ---
    async def user_materials(self, user_id: int) -> list[dict]:
        """Матеріали користувача (новіші першими) з кількістю відповідей."""
        cur = await self.conn.execute(
            "SELECT m.id, m.title, m.created_at,"
            " (SELECT COUNT(*) FROM answers a JOIN rounds r ON r.id=a.round_id"
            "   WHERE r.material_id=m.id AND r.user_id=m.user_id AND a.chosen_index IS NOT NULL) AS answers"
            " FROM materials m WHERE m.user_id=? ORDER BY m.id DESC",
            (user_id,),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def material_answers(self, material_id: int, user_id: int) -> list[dict]:
        """Усі відповіді користувача по матеріалу разом із питанням і номером раунду."""
        cur = await self.conn.execute(
            "SELECT a.confidence, a.chosen_index, a.is_correct, a.zone, a.answered_at,"
            " r.number AS round_number, q.topic, q.text, q.options_json, q.correct_index,"
            " q.explanation, q.misconceptions_json"
            " FROM answers a JOIN rounds r ON r.id=a.round_id JOIN questions q ON q.id=a.question_id"
            " WHERE r.material_id=? AND r.user_id=? AND a.chosen_index IS NOT NULL"
            " ORDER BY a.answered_at, a.id",
            (material_id, user_id),
        )
        out = []
        for r in await cur.fetchall():
            d = dict(r)
            d["options"] = json.loads(d.pop("options_json"))
            d["misconceptions"] = json.loads(d.pop("misconceptions_json"))
            out.append(d)
        return out
