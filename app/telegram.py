"""
Telegram Bot — уведомления родителю о выполненных заданиях.
Кнопки «Одобрить» и «Отклонить» прямо в чате.

Переменные окружения:
  TG_BOT_TOKEN  — токен бота от @BotFather
  TG_CHAT_ID    — ID чата/пользователя куда слать уведомления
  APP_BASE_URL  — публичный URL приложения (опционально, для deeplink)
"""

import os
import logging
import asyncio
import httpx

log = logging.getLogger(__name__)

TG_TOKEN   = os.getenv("TG_BOT_TOKEN", "")
TG_CHAT_ID = os.getenv("TG_CHAT_ID", "")
BASE_URL   = os.getenv("APP_BASE_URL", "http://localhost:5000")

TG_API = f"https://api.telegram.org/bot{TG_TOKEN}"

CAT_LABELS = {
    "house":  "🏠 Дом",
    "move":   "🏃 Активность",
    "read":   "📚 Чтение",
    "create": "🎨 Творчество",
}


def is_configured() -> bool:
    return bool(TG_TOKEN and TG_CHAT_ID)


async def send_pending_notification(
    completion_id: int,
    task_name: str,
    task_emoji: str,
    task_category: str,
    crystals: int,
) -> int | None:
    """
    Отправляет сообщение родителю с кнопками Одобрить / Отклонить.
    Возвращает telegram message_id для последующего редактирования.
    """
    if not is_configured():
        log.warning("Telegram не настроен — пропускаем уведомление")
        return None

    cat_label = CAT_LABELS.get(task_category, task_category)
    text = (
        f"👧 <b>Алиса выполнила задание!</b>\n\n"
        f"{task_emoji} <b>{task_name}</b>\n"
        f"📂 {cat_label}\n"
        f"💎 Награда: <b>{crystals} кристаллов</b>\n\n"
        f"Подтвердить выполнение?"
    )

    keyboard = {
        "inline_keyboard": [[
            {
                "text": "✅ Одобрить",
                "callback_data": f"approve:{completion_id}"
            },
            {
                "text": "❌ Отклонить",
                "callback_data": f"reject:{completion_id}"
            },
        ]]
    }

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                f"{TG_API}/sendMessage",
                json={
                    "chat_id":    TG_CHAT_ID,
                    "text":       text,
                    "parse_mode": "HTML",
                    "reply_markup": keyboard,
                },
            )
            data = resp.json()
            if data.get("ok"):
                return data["result"]["message_id"]
            else:
                log.error("Telegram sendMessage error: %s", data)
    except Exception as e:
        log.error("Telegram send failed: %s", e)

    return None


async def edit_notification(
    message_id: int,
    task_name: str,
    task_emoji: str,
    crystals: int,
    action: str,          # 'approved' | 'rejected'
    note: str = "",
) -> None:
    """Редактирует сообщение после действия — убирает кнопки, показывает результат."""
    if not is_configured() or not message_id:
        return

    icon    = "✅" if action == "approved" else "❌"
    label   = "Одобрено" if action == "approved" else "Отклонено"
    crystal_line = f"💎 +{crystals} кристаллов начислено\n" if action == "approved" else ""
    note_line    = f"📝 {note}\n" if note else ""

    text = (
        f"{icon} <b>{label}</b>\n\n"
        f"{task_emoji} {task_name}\n"
        f"{crystal_line}"
        f"{note_line}"
    )

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(
                f"{TG_API}/editMessageText",
                json={
                    "chat_id":    TG_CHAT_ID,
                    "message_id": message_id,
                    "text":       text,
                    "parse_mode": "HTML",
                },
            )
    except Exception as e:
        log.error("Telegram edit failed: %s", e)


async def send_simple(text: str) -> None:
    """Простое текстовое уведомление без кнопок."""
    if not is_configured():
        return
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(
                f"{TG_API}/sendMessage",
                json={"chat_id": TG_CHAT_ID, "text": text, "parse_mode": "HTML"},
            )
    except Exception as e:
        log.error("Telegram simple send failed: %s", e)
