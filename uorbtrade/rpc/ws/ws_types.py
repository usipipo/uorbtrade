from typing import Any, TypeVar

from websockets.asyncio.client import ClientConnection as WebSocket


WebSocketType = WebSocket
MessageType = dict[str, Any]
