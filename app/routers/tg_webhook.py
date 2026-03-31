import os
import logging
import asyncio
from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from ..database import get_db
from ..telegram import TG_TOKEN, TG_API, edit_notification, send_simple

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/tg", tags=["telegram"])

TG_SECRET = os.getenv("TG_WEBHOOK_SECRET", "")  # опционально для защиты


@router.post("/webhook")
async def tg_webhook(request: Request):
    # Опциональная проверка секрета
    if TG_SECRET:
        secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if secret != TG_SECRET:
            return Response(status_code=403)

    log.info("action set telegram approve")

    try:
        update = await request.json()
    except Exception:
        return Response(status_code=400)

    # Обрабатываем только callback_query (нажатие инлайн-кнопок)
    cb = update.get("callback_query")
    if not cb:
        return JSONResponse({"ok": True})

    callback_id = cb.get("id")
    callback_data = cb.get("data", "")
    from_user = cb.get("from", {}).get("first_name", "Родитель")

    # Формат: "approve:123" или "reject:123"
    try:
        action, comp_id_str = callback_data.split(":", 1)
        comp_id = int(comp_id_str)
    except (ValueError, AttributeError):
        await _answer_callback(callback_id, "⚠️ Неверный формат")
        return JSONResponse({"ok": True})

    if action not in ("approve", "reject"):
        await _answer_callback(callback_id, "⚠️ Неизвестное действие")
        return JSONResponse({"ok": True})

    conn = get_db()
    try:
        # JOIN с явными алиасами, но без несуществующих колонок
        comp = conn.execute(
            """SELECT c.*, t.name AS task_name, t.emoji AS task_emoji
               FROM completions c
               JOIN tasks t ON c.task_id = t.id
               WHERE c.id = ?""",
            (comp_id,),
        ).fetchone()

        # Fallback если join не сработал
        if not comp:
            comp = conn.execute(
                "SELECT * FROM completions WHERE id=?", (comp_id,)
            ).fetchone()

        if not comp:
            await _answer_callback(callback_id, "❓ Задание не найдено")
            return JSONResponse({"ok": True})

        if comp["status"] != "pending":
            status_label = "уже одобрено" if comp["status"] == "approved" else "уже отклонено"
            await _answer_callback(callback_id, f"ℹ️ Задание {status_label}")
            return JSONResponse({"ok": True})

        # Получаем необходимые поля
        task_name = comp["task_name"] or "Задание"
        task_emoji = comp["task_emoji"] or "📋"
        crystals = comp["crystals_awarded"]  # всегда есть в completions
        tg_msg_id = comp["tg_message_id"]  # может быть None

        if action == "approve":
            conn.execute(
                "UPDATE completions SET status='approved', approved_at=datetime('now'), note=? WHERE id=?",
                (f"Одобрено через Telegram ({from_user})", comp_id),
            )
            conn.execute(
                "UPDATE balance SET crystals=crystals+?, total_earned=total_earned+? WHERE id=1",
                (crystals, crystals),
            )
            conn.commit()
            await _answer_callback(callback_id, f"✅ Одобрено! +{crystals} 💎")

            if tg_msg_id:
                asyncio.create_task(_safe_edit_notification(
                    tg_msg_id, task_name, task_emoji, crystals,
                    "approved", f"Одобрено через Telegram"
                ))

        else:  # reject
            conn.execute(
                "UPDATE completions SET status='rejected', approved_at=datetime('now'), note=? WHERE id=?",
                ("Отклонено через Telegram", comp_id),
            )
            conn.commit()
            await _answer_callback(callback_id, "❌ Отклонено")

            if tg_msg_id:
                asyncio.create_task(_safe_edit_notification(
                    tg_msg_id, task_name, task_emoji, crystals,
                    "rejected", "Отклонено через Telegram"
                ))

    finally:
        conn.close()

    return JSONResponse({"ok": True})


async def _safe_edit_notification(tg_msg_id, task_name, task_emoji, crystals, status, note):
    """Обёртка для edit_notification с логированием ошибок."""
    try:
        await edit_notification(tg_msg_id, task_name, task_emoji, crystals, status, note)
    except Exception as e:
        log.error("edit_notification failed: %s", e)


async def _answer_callback(callback_query_id: str, text: str) -> None:
    """Отвечает на callback чтобы убрать часики в Telegram."""
    import httpx
    if not callback_query_id:
        return
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            await client.post(
                f"{TG_API}/answerCallbackQuery",
                json={"callback_query_id": callback_query_id, "text": text},
            )
    except Exception as e:
        log.error("answerCallbackQuery failed: %s", e)