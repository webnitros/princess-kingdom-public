import os
import secrets
from fastapi import Header, HTTPException, status
from .database import get_db

PARENT_PASSWORD = os.getenv("PARENT_PASSWORD", "mama123")


def create_session() -> str:
    token = secrets.token_hex(32)
    conn = get_db()
    conn.execute("INSERT INTO sessions (token) VALUES (?)", (token,))
    conn.commit()
    conn.close()
    return token


def delete_session(token: str) -> None:
    conn = get_db()
    conn.execute("DELETE FROM sessions WHERE token=?", (token,))
    conn.commit()
    conn.close()


def verify_token(x_parent_token: str = Header(..., alias="X-Parent-Token")) -> str:
    conn = get_db()
    row = conn.execute("SELECT token FROM sessions WHERE token=?", (x_parent_token,)).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Неверный или просроченный токен")
    return x_parent_token
