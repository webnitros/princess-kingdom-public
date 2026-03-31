from pathlib import Path
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from .database import init_db
from .ws import ws_manager
from .routers.child import router as child_router
from .routers.parent import router as parent_router
from .routers.tg_webhook import router as tg_router

init_db()

app = FastAPI(title="Princess Quest API", version="3.1.0", docs_url="/api/docs")

app.include_router(child_router)
app.include_router(parent_router)
app.include_router(tg_router)

FRONTEND = Path(__file__).parent.parent / "frontend"


# ── WebSocket ─────────────────────────────────────────────────────────────────

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws_manager.connect(ws)
    try:
        # Держим соединение живым, читаем ping-сообщения от клиента
        while True:
            data = await ws.receive_text()
            # Клиент может слать {"type":"ping"} — отвечаем pong
            if data.strip() == '{"type":"ping"}' or "ping" in data:
                await ws.send_text('{"event":"pong"}')
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)
    except Exception:
        ws_manager.disconnect(ws)


# ── Static pages ──────────────────────────────────────────────────────────────

@app.get("/", include_in_schema=False)
def child_ui():
    return FileResponse(FRONTEND / "child.html")


@app.get("/parent", include_in_schema=False)
def parent_ui():
    return FileResponse(FRONTEND / "parent.html")


if (FRONTEND / "static").exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND / "static")), name="static")
