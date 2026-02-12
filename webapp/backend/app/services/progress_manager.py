"""
Progress Manager Service

Manages WebSocket connections and broadcasts progress events.
"""
import asyncio
import json
import logging
from typing import Dict, Set, Any
from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ProgressManager:
    """
    Manages WebSocket connections for real-time progress updates.
    
    Supports multiple clients subscribing to the same test run.
    """
    
    def __init__(self):
        # Map of run_id -> set of WebSocket connections
        self._connections: Dict[str, Set[WebSocket]] = {}
        self._lock = asyncio.Lock()
    
    async def connect(self, run_id: str, websocket: WebSocket):
        """Register a WebSocket connection for a run."""
        await websocket.accept()
        
        async with self._lock:
            if run_id not in self._connections:
                self._connections[run_id] = set()
            self._connections[run_id].add(websocket)
        
        logger.info(f"WebSocket connected for run {run_id}")
    
    async def disconnect(self, run_id: str, websocket: WebSocket):
        """Remove a WebSocket connection."""
        async with self._lock:
            if run_id in self._connections:
                self._connections[run_id].discard(websocket)
                if not self._connections[run_id]:
                    del self._connections[run_id]
        
        logger.info(f"WebSocket disconnected for run {run_id}")
    
    async def broadcast(self, run_id: str, message: Dict[str, Any]):
        """Broadcast a message to all connections for a run."""
        async with self._lock:
            connections = self._connections.get(run_id, set()).copy()
        
        if not connections:
            return
        
        message_json = json.dumps(message)
        
        # Send to all connected clients
        disconnected = []
        for websocket in connections:
            try:
                await websocket.send_text(message_json)
            except Exception as e:
                logger.warning(f"Failed to send to WebSocket: {e}")
                disconnected.append(websocket)
        
        # Clean up disconnected clients
        if disconnected:
            async with self._lock:
                for ws in disconnected:
                    if run_id in self._connections:
                        self._connections[run_id].discard(ws)
    
    async def broadcast_all(self, message: Dict[str, Any]):
        """Broadcast a message to all connections."""
        async with self._lock:
            all_connections = set()
            for connections in self._connections.values():
                all_connections.update(connections)
        
        if not all_connections:
            return
        
        message_json = json.dumps(message)
        
        for websocket in all_connections:
            try:
                await websocket.send_text(message_json)
            except Exception:
                pass


# Singleton instance
progress_manager = ProgressManager()
