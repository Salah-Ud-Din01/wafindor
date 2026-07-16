from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status

from app.live import hub
from app.security import Principal, ws_principal

router = APIRouter()


@router.websocket("/ws/live")
async def live(
    ws: WebSocket,
    session_id: int | None = None,
    principal: Principal | None = Depends(ws_principal),
):
    """Pushes session/readings/steps/positions events to the dashboard.

    Connect with ?token=<admin key>, optionally &session_id=<id> to only get
    events of one session.
    """
    if principal is None or not principal.is_admin:
        await ws.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    await hub.connect(ws, session_id)
    try:
        await ws.send_json({"type": "hello", "session_id": session_id})
        while True:
            # we don't expect messages, but this notices disconnects and lets
            # the client send pings
            msg = await ws.receive_text()
            if msg == "ping":
                await ws.send_text('{"type":"pong"}')
    except WebSocketDisconnect:
        pass
    finally:
        await hub.disconnect(ws)
