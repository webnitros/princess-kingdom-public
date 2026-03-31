import asyncio
from datetime import date
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException

from ..database import get_db
from ..auth import verify_token, create_session, delete_session, PARENT_PASSWORD
from ..telegram import edit_notification
from ..ws import ws_manager
from ..schemas import (
    LoginRequest, TokenResponse,
    TaskCreate, TaskUpdate,
    RewardCreate, RewardUpdate,
    ApproveRequest, RejectRequest,
    CompletionOut, AdjustRequest, StatsOut,
)

router = APIRouter(prefix="/api/parent", tags=["parent"])
Token = Annotated[str, Depends(verify_token)]


def _get_balance(conn):
    row = conn.execute("SELECT crystals, total_earned FROM balance WHERE id=1").fetchone()
    return row["crystals"], row["total_earned"]


def _pending_count(conn) -> int:
    return conn.execute("SELECT COUNT(*) FROM completions WHERE status='pending'").fetchone()[0]


# ── Auth ──────────────────────────────────────────────────────────────────────

@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest):
    if body.password != PARENT_PASSWORD:
        raise HTTPException(403, "Неверный пароль")
    return {"token": create_session()}

@router.post("/logout")
def logout(token: Token):
    delete_session(token)
    return {"ok": True}


# ── Pending ───────────────────────────────────────────────────────────────────

@router.get("/pending", response_model=list[CompletionOut])
def get_pending(token: Token):
    conn = get_db()
    rows = conn.execute(
        """SELECT c.id, c.task_id, c.crystals_awarded, c.completed_at, c.note,
                  t.name, t.emoji, t.category, t.description
           FROM completions c JOIN tasks t ON c.task_id=t.id
           WHERE c.status='pending' ORDER BY c.completed_at DESC"""
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@router.post("/completions/{comp_id}/approve")
async def approve(comp_id: int, body: ApproveRequest, token: Token):
    conn = get_db()
    comp = conn.execute("SELECT * FROM completions WHERE id=? AND status='pending'", (comp_id,)).fetchone()
    if not comp:
        conn.close()
        raise HTTPException(404, "Не найдено или уже обработано")

    task = conn.execute("SELECT name, emoji FROM tasks WHERE id=?", (comp["task_id"],)).fetchone()
    conn.execute(
        "UPDATE completions SET status='approved', approved_at=datetime('now'), note=? WHERE id=?",
        (body.note, comp_id),
    )
    conn.execute(
        "UPDATE balance SET crystals=crystals+?, total_earned=total_earned+? WHERE id=1",
        (comp["crystals_awarded"], comp["crystals_awarded"]),
    )
    conn.commit()

    crystals, total_earned = _get_balance(conn)
    pending = _pending_count(conn)
    tg_msg_id = comp["tg_message_id"]
    conn.close()

    asyncio.create_task(ws_manager.broadcast_balance(crystals, total_earned))
    asyncio.create_task(ws_manager.broadcast_pending(pending))
    asyncio.create_task(ws_manager.broadcast_task_update(comp_id, comp["task_id"], "approved", comp["crystals_awarded"]))

    if tg_msg_id and task:
        asyncio.create_task(edit_notification(
            tg_msg_id, task["name"], task["emoji"], comp["crystals_awarded"], "approved", body.note
        ))
    return {"ok": True, "crystals": comp["crystals_awarded"]}


@router.post("/completions/{comp_id}/reject")
async def reject(comp_id: int, body: RejectRequest, token: Token):
    conn = get_db()
    comp = conn.execute("SELECT * FROM completions WHERE id=? AND status='pending'", (comp_id,)).fetchone()
    if not comp:
        conn.close()
        raise HTTPException(404, "Не найдено")

    task = conn.execute("SELECT name, emoji FROM tasks WHERE id=?", (comp["task_id"],)).fetchone()
    conn.execute(
        "UPDATE completions SET status='rejected', approved_at=datetime('now'), note=? WHERE id=? AND status='pending'",
        (body.note, comp_id),
    )
    conn.commit()

    pending = _pending_count(conn)
    tg_msg_id = comp["tg_message_id"]
    conn.close()

    asyncio.create_task(ws_manager.broadcast_pending(pending))
    asyncio.create_task(ws_manager.broadcast_task_update(comp_id, comp["task_id"], "rejected", 0))

    if tg_msg_id and task:
        asyncio.create_task(edit_notification(
            tg_msg_id, task["name"], task["emoji"], comp["crystals_awarded"], "rejected", body.note
        ))
    return {"ok": True}


# ── Tasks CRUD ────────────────────────────────────────────────────────────────

@router.get("/tasks")
def get_tasks(token: Token):
    conn = get_db()
    rows = conn.execute("SELECT * FROM tasks ORDER BY category, id").fetchall()
    conn.close()
    return [dict(r) for r in rows]

@router.post("/tasks", status_code=201)
def create_task(body: TaskCreate, token: Token):
    conn = get_db()
    conn.execute(
        "INSERT INTO tasks (category,emoji,name,description,crystals,active,requires_confirm) VALUES (?,?,?,?,?,?,?)",
        (body.category, body.emoji, body.name, body.description, body.crystals, body.active, body.requires_confirm),
    )
    conn.commit(); conn.close()
    return {"ok": True}

@router.put("/tasks/{task_id}")
def update_task(task_id: int, body: TaskUpdate, token: Token):
    conn = get_db()
    conn.execute(
        "UPDATE tasks SET category=?,emoji=?,name=?,description=?,crystals=?,active=?,requires_confirm=? WHERE id=?",
        (body.category, body.emoji, body.name, body.description, body.crystals, body.active, body.requires_confirm, task_id),
    )
    conn.commit(); conn.close()
    return {"ok": True}

@router.delete("/tasks/{task_id}")
def delete_task(task_id: int, token: Token):
    conn = get_db()
    conn.execute("UPDATE tasks SET active=0 WHERE id=?", (task_id,))
    conn.commit(); conn.close()
    return {"ok": True}


# ── Rewards CRUD ──────────────────────────────────────────────────────────────

@router.get("/rewards")
def get_rewards(token: Token):
    conn = get_db()
    rows = conn.execute("SELECT * FROM rewards ORDER BY category, cost").fetchall()
    conn.close()
    return [dict(r) for r in rows]

@router.post("/rewards", status_code=201)
def create_reward(body: RewardCreate, token: Token):
    conn = get_db()
    conn.execute(
        "INSERT INTO rewards (category,emoji,name,description,cost,active) VALUES (?,?,?,?,?,?)",
        (body.category, body.emoji, body.name, body.description, body.cost, body.active),
    )
    conn.commit(); conn.close()
    return {"ok": True}

@router.put("/rewards/{reward_id}")
def update_reward(reward_id: int, body: RewardUpdate, token: Token):
    conn = get_db()
    conn.execute(
        "UPDATE rewards SET category=?,emoji=?,name=?,description=?,cost=?,active=? WHERE id=?",
        (body.category, body.emoji, body.name, body.description, body.cost, body.active, reward_id),
    )
    conn.commit(); conn.close()
    return {"ok": True}

@router.delete("/rewards/{reward_id}")
def delete_reward(reward_id: int, token: Token):
    conn = get_db()
    conn.execute("UPDATE rewards SET active=0 WHERE id=?", (reward_id,))
    conn.commit(); conn.close()
    return {"ok": True}


# ── Balance ───────────────────────────────────────────────────────────────────

@router.post("/balance/adjust")
async def adjust_balance(body: AdjustRequest, token: Token):
    conn = get_db()
    if body.amount >= 0:
        conn.execute("UPDATE balance SET crystals=crystals+?, total_earned=total_earned+? WHERE id=1", (body.amount, body.amount))
    else:
        conn.execute("UPDATE balance SET crystals=MAX(0, crystals+?) WHERE id=1", (body.amount,))
    conn.commit()
    crystals, total_earned = _get_balance(conn)
    conn.close()
    asyncio.create_task(ws_manager.broadcast_balance(crystals, total_earned))
    return {"ok": True}


# ── Stats & Activity ──────────────────────────────────────────────────────────

@router.get("/stats", response_model=StatsOut)
def get_stats(token: Token):
    conn = get_db()
    bal = dict(conn.execute("SELECT crystals, total_earned FROM balance WHERE id=1").fetchone())
    pending_count = _pending_count(conn)
    today_approved = conn.execute(
        "SELECT COUNT(*) FROM completions WHERE status='approved' AND date(approved_at)=?",
        (date.today().isoformat(),),
    ).fetchone()[0]
    total_active_tasks = conn.execute("SELECT COUNT(*) FROM tasks WHERE active=1").fetchone()[0]
    conn.close()
    return {"balance": bal, "pending_count": pending_count, "today_approved": today_approved, "total_active_tasks": total_active_tasks}


@router.get("/activity")
def get_activity(token: Token):
    conn = get_db()
    comps = conn.execute(
        """SELECT c.id, c.status, c.crystals_awarded, c.completed_at, c.approved_at, c.note,
                  t.name, t.emoji, t.category
           FROM completions c JOIN tasks t ON c.task_id=t.id
           ORDER BY c.completed_at DESC LIMIT 100"""
    ).fetchall()
    reds = conn.execute(
        """SELECT r.id, r.cost_at_time, r.redeemed_at, rw.name, rw.emoji
           FROM redemptions r JOIN rewards rw ON r.reward_id=rw.id
           ORDER BY r.redeemed_at DESC LIMIT 50"""
    ).fetchall()
    conn.close()
    return {"completions": [dict(c) for c in comps], "redemptions": [dict(r) for r in reds]}


# ── Bulk Actions ──────────────────────────────────────────────────────────────

@router.post("/reset-today")
async def reset_today(token: Token):
    conn = get_db()
    today = date.today().isoformat()
    # Удаляем все выполнения за сегодня (и pending, и approved)
    conn.execute(
        "DELETE FROM completions WHERE date(completed_at) = ?",
        (today,)
    )
    conn.commit()
    
    # Обновляем UI через WebSocket
    pending_count = _pending_count(conn)
    conn.close()
    
    asyncio.create_task(ws_manager.broadcast_pending(pending_count))
    # Мы не откатываем баланс, так как это "сброс выполненных заданий", а не "отмена всех действий".
    # Но если нужно, чтобы задания в детском интерфейсе снова стали доступными, этого достаточно.
    
    return {"ok": True}
