import asyncio
from datetime import date
from fastapi import APIRouter, HTTPException

from ..database import get_db
from ..schemas import TaskOut, BalanceOut, HistoryItem
from ..telegram import send_pending_notification
from ..ws import ws_manager

router = APIRouter(prefix="/api", tags=["child"])


def _get_balance(conn):
    row = conn.execute("SELECT crystals, total_earned FROM balance WHERE id=1").fetchone()
    return row["crystals"], row["total_earned"]


@router.get("/tasks", response_model=list[TaskOut])
def list_tasks():
    conn = get_db()
    tasks = conn.execute(
        "SELECT * FROM tasks WHERE active=1 ORDER BY category, id"
    ).fetchall()
    today = date.today().isoformat()
    rows = conn.execute(
        "SELECT task_id, status FROM completions WHERE date(completed_at)=? ORDER BY id DESC",
        (today,),
    ).fetchall()
    conn.close()
    done_map: dict[int, str] = {}
    for r in rows:
        if r["task_id"] not in done_map:
            done_map[r["task_id"]] = r["status"]
    return [{**dict(t), "done_today": done_map.get(t["id"])} for t in tasks]


@router.post("/tasks/{task_id}/complete")
async def complete_task(task_id: int):
    conn = get_db()
    task = conn.execute(
        "SELECT * FROM tasks WHERE id=? AND active=1", (task_id,)
    ).fetchone()
    if not task:
        conn.close()
        raise HTTPException(404, "Задание не найдено")

    today = date.today().isoformat()
    already = conn.execute(
        "SELECT id FROM completions WHERE task_id=? AND status IN ('pending','approved') AND date(completed_at)=?",
        (task_id, today),
    ).fetchone()
    if already:
        conn.close()
        raise HTTPException(400, "Уже выполнено сегодня")

    requires_confirm = bool(task["requires_confirm"])

    if requires_confirm:
        cursor = conn.execute(
            "INSERT INTO completions (task_id, status, crystals_awarded) VALUES (?,?,?)",
            (task_id, "pending", task["crystals"]),
        )
        comp_id = cursor.lastrowid
        conn.commit()

        # Считаем pending для broadcast
        pending_count = conn.execute(
            "SELECT COUNT(*) FROM completions WHERE status='pending'"
        ).fetchone()[0]
        conn.close()

        # Broadcast новое pending
        asyncio.create_task(ws_manager.broadcast_pending(pending_count))

        # Telegram notification
        async def notify():
            msg_id = await send_pending_notification(
                completion_id=comp_id,
                task_name=task["name"],
                task_emoji=task["emoji"],
                task_category=task["category"],
                crystals=task["crystals"],
            )
            if msg_id:
                c2 = get_db()
                c2.execute("UPDATE completions SET tg_message_id=? WHERE id=?", (msg_id, comp_id))
                c2.commit()
                c2.close()

        asyncio.create_task(notify())
        return {"ok": True, "requires_confirm": True, "status": "pending"}

    else:
        # Авто-одобрение
        conn.execute(
            "INSERT INTO completions (task_id, status, crystals_awarded, approved_at) VALUES (?,?,?,datetime('now'))",
            (task_id, "approved", task["crystals"]),
        )
        conn.execute(
            "UPDATE balance SET crystals=crystals+?, total_earned=total_earned+? WHERE id=1",
            (task["crystals"], task["crystals"]),
        )
        conn.commit()
        crystals, total_earned = _get_balance(conn)
        conn.close()

        asyncio.create_task(ws_manager.broadcast_balance(crystals, total_earned))
        asyncio.create_task(ws_manager.broadcast_task_update(0, task_id, "approved", task["crystals"]))
        return {"ok": True, "requires_confirm": False, "status": "approved", "crystals": task["crystals"]}


@router.get("/rewards")
def list_rewards():
    conn = get_db()
    rewards = conn.execute(
        "SELECT * FROM rewards WHERE active=1 ORDER BY category, cost"
    ).fetchall()
    bal = conn.execute("SELECT crystals FROM balance WHERE id=1").fetchone()
    conn.close()
    return {
        "rewards": [dict(r) for r in rewards],
        "balance": bal["crystals"] if bal else 0,
    }


@router.post("/rewards/{reward_id}/redeem")
async def redeem_reward(reward_id: int):
    conn = get_db()
    reward = conn.execute(
        "SELECT * FROM rewards WHERE id=? AND active=1", (reward_id,)
    ).fetchone()
    if not reward:
        conn.close()
        raise HTTPException(404, "Награда не найдена")

    # Читаем актуальный баланс внутри той же транзакции
    bal_row = conn.execute("SELECT crystals FROM balance WHERE id=1").fetchone()
    current_balance = bal_row["crystals"] if bal_row else 0

    if current_balance < reward["cost"]:
        conn.close()
        raise HTTPException(400, f"Недостаточно кристаллов: нужно {reward['cost']}, есть {current_balance}")

    conn.execute(
        "INSERT INTO redemptions (reward_id, cost_at_time) VALUES (?,?)",
        (reward_id, reward["cost"]),
    )
    conn.execute(
        "UPDATE balance SET crystals=crystals-? WHERE id=1",
        (reward["cost"],),
    )
    conn.commit()
    crystals, total_earned = _get_balance(conn)
    conn.close()

    asyncio.create_task(ws_manager.broadcast_balance(crystals, total_earned))
    return {"ok": True, "spent": reward["cost"], "balance": crystals}


@router.get("/balance", response_model=BalanceOut)
def get_balance():
    conn = get_db()
    row = conn.execute("SELECT crystals, total_earned FROM balance WHERE id=1").fetchone()
    conn.close()
    return dict(row)


@router.get("/history", response_model=list[HistoryItem])
def get_history():
    conn = get_db()
    comps = conn.execute(
        """SELECT c.status, c.crystals_awarded, c.completed_at, c.note, t.name, t.emoji
           FROM completions c JOIN tasks t ON c.task_id=t.id
           ORDER BY c.completed_at DESC LIMIT 60"""
    ).fetchall()
    reds = conn.execute(
        """SELECT r.cost_at_time, r.redeemed_at, rw.name, rw.emoji
           FROM redemptions r JOIN rewards rw ON r.reward_id=rw.id
           ORDER BY r.redeemed_at DESC LIMIT 30"""
    ).fetchall()
    conn.close()
    history = [
        HistoryItem(type="completion", status=c["status"], amount=c["crystals_awarded"],
                    name=c["name"], emoji=c["emoji"], time=c["completed_at"], note=c["note"] or "")
        for c in comps
    ] + [
        HistoryItem(type="redemption", status="spent", amount=r["cost_at_time"],
                    name=r["name"], emoji=r["emoji"], time=r["redeemed_at"])
        for r in reds
    ]
    history.sort(key=lambda x: x.time, reverse=True)
    return history[:60]
