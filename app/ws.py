"""
WebSocket менеджер.
Клиенты подключаются к /ws и получают push-уведомления при любых изменениях:
  - новое задание на проверке
  - задание одобрено/отклонено
  - баланс изменился
  - новый приз потрачен
"""

import json
import logging
from typing import Literal
from fastapi import WebSocket

log = logging.getLogger(__name__)


class WSManager:
    def __init__(self):
        self._clients: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self._clients.append(ws)
        log.info("WS connect, total=%d", len(self._clients))

    def disconnect(self, ws: WebSocket):
        self._clients.remove(ws)
        log.info("WS disconnect, total=%d", len(self._clients))

    async def broadcast(self, event: str, data: dict):
        """Рассылает событие всем подключённым клиентам."""
        msg = json.dumps({"event": event, "data": data}, ensure_ascii=False)
        dead = []
        for ws in self._clients:
            try:
                await ws.send_text(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            try:
                self._clients.remove(ws)
            except ValueError:
                pass

    async def broadcast_balance(self, crystals: int, total_earned: int):
        await self.broadcast("balance", {"crystals": crystals, "total_earned": total_earned})

    async def broadcast_pending(self, count: int):
        await self.broadcast("pending_count", {"count": count})

    async def broadcast_task_update(self, comp_id: int, task_id: int, status: str, crystals: int):
        await self.broadcast("task_status", {
            "comp_id": comp_id, "task_id": task_id,
            "status": status, "crystals": crystals,
        })


# Глобальный синглтон
ws_manager = WSManager()
