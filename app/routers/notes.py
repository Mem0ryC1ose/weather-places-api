"""CRUD нотаток до місць (погодний щоденник)."""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from app.auth import require_api_key
from app.db import get_db, now_iso
from app.routers.locations import get_owned_location

router = APIRouter(prefix="/api/v1", tags=["notes"])


class NoteIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=2000)


def note_to_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "location_id": row["location_id"],
        "text": row["text"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def get_owned_note(conn: sqlite3.Connection, key_id: int, note_id: int) -> sqlite3.Row:
    """Нотатка цього ключа або 404 (так само, як для місць)."""
    row = conn.execute(
        "SELECT * FROM notes WHERE id = ? AND key_id = ?", (note_id, key_id)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Note not found")
    return row


@router.get("/locations/{location_id}/notes")
def list_notes(location_id: int, key_id: int = Depends(require_api_key)):
    """Нотатки до місця (найновіші першими)."""
    with get_db() as conn:
        get_owned_location(conn, key_id, location_id)  # чуже місце -> 404
        rows = conn.execute(
            "SELECT * FROM notes WHERE location_id = ? AND key_id = ? ORDER BY id DESC",
            (location_id, key_id),
        ).fetchall()
    return [note_to_dict(r) for r in rows]


@router.post("/locations/{location_id}/notes", status_code=status.HTTP_201_CREATED)
def create_note(location_id: int, body: NoteIn, key_id: int = Depends(require_api_key)):
    """Додати нотатку до місця."""
    now = now_iso()
    with get_db() as conn:
        get_owned_location(conn, key_id, location_id)
        cursor = conn.execute(
            "INSERT INTO notes (location_id, key_id, text, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (location_id, key_id, body.text, now, now),
        )
        row = get_owned_note(conn, key_id, cursor.lastrowid)
    return note_to_dict(row)


@router.put("/notes/{note_id}")
def update_note(note_id: int, body: NoteIn, key_id: int = Depends(require_api_key)):
    """Змінити текст нотатки."""
    with get_db() as conn:
        get_owned_note(conn, key_id, note_id)
        conn.execute(
            "UPDATE notes SET text = ?, updated_at = ? WHERE id = ? AND key_id = ?",
            (body.text, now_iso(), note_id, key_id),
        )
        row = get_owned_note(conn, key_id, note_id)
    return note_to_dict(row)


@router.delete("/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(note_id: int, key_id: int = Depends(require_api_key)):
    """Видалити нотатку."""
    with get_db() as conn:
        get_owned_note(conn, key_id, note_id)
        conn.execute("DELETE FROM notes WHERE id = ? AND key_id = ?", (note_id, key_id))
