import aiosqlite
import json
from datetime import datetime
import os

DB_FILENAME = "minutesmaster.db"

async def init_db():
    """Initializes the SQLite database with required tables."""
    async with aiosqlite.connect(DB_FILENAME) as db:
        await db.execute('''
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                start_time TEXT NOT NULL,
                end_time TEXT,
                title TEXT,
                status TEXT DEFAULT 'active'
            )
        ''')
        
        await db.execute('''
            CREATE TABLE IF NOT EXISTS transcripts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER,
                speaker TEXT,
                text TEXT,
                timestamp TEXT,
                is_final BOOLEAN,
                FOREIGN KEY (session_id) REFERENCES sessions (id)
            )
        ''')

        await db.execute('''
            CREATE TABLE IF NOT EXISTS summaries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER,
                content TEXT,
                created_at TEXT,
                FOREIGN KEY (session_id) REFERENCES sessions (id)
            )
        ''')
        await db.commit()

async def create_session() -> int:
    """Creates a new meeting session and returns its ID."""
    now = datetime.now()
    start_time_str = now.isoformat()
    title = f"Meeting {now.strftime('%Y-%m-%d %H:%M')}"
    
    async with aiosqlite.connect(DB_FILENAME) as db:
        cursor = await db.execute(
            "INSERT INTO sessions (start_time, title) VALUES (?, ?)", 
            (start_time_str, title)
        )
        await db.commit()
        return cursor.lastrowid

async def save_transcript_line(session_id: int, speaker: str, text: str, timestamp: str, is_final: bool = True):
    """Saves a finalized distinct transcript utterance."""
    async with aiosqlite.connect(DB_FILENAME) as db:
        await db.execute(
            "INSERT INTO transcripts (session_id, speaker, text, timestamp, is_final) VALUES (?, ?, ?, ?, ?)",
            (session_id, speaker, text, timestamp, is_final)
        )
        await db.commit()

async def end_session(session_id: int):
    """Marks a session as completed."""
    end_time_str = datetime.now().isoformat()
    async with aiosqlite.connect(DB_FILENAME) as db:
        await db.execute(
            "UPDATE sessions SET end_time = ?, status = 'completed' WHERE id = ?",
            (end_time_str, session_id)
        )
        await db.commit()

async def save_summary(session_id: int, content: str):
    """Saves the final generated Claude summary."""
    created_at = datetime.now().isoformat()
    async with aiosqlite.connect(DB_FILENAME) as db:
        await db.execute(
            "INSERT INTO summaries (session_id, content, created_at) VALUES (?, ?, ?)",
            (session_id, content, created_at)
        )
        await db.commit()

async def get_full_transcript(session_id: int) -> list:
    """Retrieves the full ordered transcript for a session."""
    async with aiosqlite.connect(DB_FILENAME) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT speaker, text, timestamp FROM transcripts WHERE session_id = ? AND is_final = 1 ORDER BY id ASC",
            (session_id,)
        ) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

async def get_session_summary(session_id: int) -> dict:
    async with aiosqlite.connect(DB_FILENAME) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT content FROM summaries WHERE session_id = ?", (session_id,)) as cursor:
            row = await cursor.fetchone()
            if row:
                return {"content": row["content"]}
            return None
