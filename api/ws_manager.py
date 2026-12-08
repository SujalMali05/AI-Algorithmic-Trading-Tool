"""WebSocket connection manager for real-time AlgoTrade AI dashboard streaming."""

from __future__ import annotations

import asyncio
import json
import logging
import math
from typing import Any, Dict, List, Optional

from fastapi import WebSocket

logger = logging.getLogger(__name__)


def _sanitize_json_value(value: Any) -> Any:
    """Recursively replace non-finite floats and non-JSON scalars safely."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {str(k): _sanitize_json_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_sanitize_json_value(item) for item in value]
    # Convert numpy / pandas scalar numbers without importing heavy deps
    if hasattr(value, "item") and callable(value.item):
        try:
            return _sanitize_json_value(value.item())
        except Exception:
            return str(value)
    if hasattr(value, "isoformat") and callable(value.isoformat):
        try:
            return value.isoformat()
        except Exception:
            return str(value)
    return value


def serialize_ws_message(message: Dict[str, Any]) -> str:
    """Serialize a WebSocket payload to strict JSON (no NaN/Infinity tokens)."""
    cleaned = _sanitize_json_value(message)
    return json.dumps(cleaned, allow_nan=False, default=str)


class ConnectionManager:
    """Manages concurrent WebSocket clients with serialized per-socket sends."""

    def __init__(self, send_timeout_seconds: float = 5.0) -> None:
        self._connections: Dict[WebSocket, asyncio.Lock] = {}
        self._client_envs: Dict[WebSocket, str] = {}
        self._send_timeout_seconds = send_timeout_seconds

    @property
    def connection_count(self) -> int:
        return len(self._connections)

    def get_active_envs(self) -> List[str]:
        envs = list(dict.fromkeys(self._client_envs.values()))
        return envs if envs else ["main"]

    async def connect(self, websocket: WebSocket, env_id: str = "main") -> None:
        """Accept an incoming WebSocket connection and register its environment."""
        await websocket.accept()
        self._connections[websocket] = asyncio.Lock()
        self._client_envs[websocket] = str(env_id or "main")
        logger.info("WebSocket client connected (env=%s, active=%d)", self._client_envs[websocket], len(self._connections))

    def disconnect(self, websocket: WebSocket) -> None:
        """Remove a WebSocket client cleanly (idempotent, cancellation-safe)."""
        removed = self._connections.pop(websocket, None)
        self._client_envs.pop(websocket, None)
        if removed is not None:
            logger.info("WebSocket client disconnected (active=%d)", len(self._connections))

    async def _send_text_locked(
        self, websocket: WebSocket, send_lock: asyncio.Lock, payload: str
    ) -> Optional[WebSocket]:
        """Send serialized text to one client under its lock; return socket on failure."""
        try:
            async with send_lock:
                await asyncio.wait_for(
                    websocket.send_text(payload),
                    timeout=self._send_timeout_seconds,
                )
            return None
        except Exception as exc:
            logger.debug("WebSocket send failed, pruning client: %s", exc)
            return websocket

    async def send_personal_message(
        self, message: Dict[str, Any], websocket: WebSocket
    ) -> bool:
        """Send a JSON message to a single connected WebSocket client."""
        send_lock = self._connections.get(websocket)
        if send_lock is None:
            return False

        payload = serialize_ws_message(message)
        failed = await self._send_text_locked(websocket, send_lock, payload)
        if failed is not None:
            self.disconnect(failed)
            return False
        return True

    async def broadcast(self, message: Dict[str, Any], env_id: Optional[str] = None) -> int:
        """Broadcast a JSON message concurrently to all matching connected WebSocket clients."""
        snapshot = [
            (ws, lock)
            for ws, lock in self._connections.items()
            if env_id is None or self._client_envs.get(ws, "main") == env_id
        ]
        if not snapshot:
            return 0

        payload = serialize_ws_message(message)
        results = await asyncio.gather(
            *(self._send_text_locked(ws, lock, payload) for ws, lock in snapshot),
            return_exceptions=False,
        )

        dead_sockets = [ws for ws in results if ws is not None]
        for ws in dead_sockets:
            self.disconnect(ws)

        return len(snapshot) - len(dead_sockets)
