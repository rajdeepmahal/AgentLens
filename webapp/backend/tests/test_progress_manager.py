"""
Tests for ProgressManager WebSocket connection management.

Covers:
  1. Connect — registers websocket, calls accept()
  2. Disconnect — removes websocket, cleans up empty run keys
  3. Broadcast — sends JSON to all, handles disconnected clients
  4. Broadcast all — sends to all runs
  5. Multiple clients on same run
"""
import asyncio
import json
import os
import sys
from unittest.mock import AsyncMock, MagicMock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.progress_manager import ProgressManager


# ═══════════════════════════════════════════════════════════════
# PROGRESS MANAGER TESTS
# ═══════════════════════════════════════════════════════════════


class TestProgressManager:
    """Given a ProgressManager instance, connection management and broadcasting should work."""

    @pytest.fixture
    def manager(self) -> ProgressManager:
        return ProgressManager()

    def _make_ws(self) -> AsyncMock:
        ws = AsyncMock()
        ws.accept = AsyncMock()
        ws.send_text = AsyncMock()
        return ws

    @pytest.mark.asyncio
    async def test_connect_registers_websocket(self, manager):
        """When a websocket connects, then it is registered and accept() is called."""
        ws = self._make_ws()
        await manager.connect("run-1", ws)
        ws.accept.assert_awaited_once()
        assert ws in manager._connections["run-1"]

    @pytest.mark.asyncio
    async def test_disconnect_removes_websocket(self, manager):
        """When a websocket disconnects, then it is removed from the set."""
        ws = self._make_ws()
        await manager.connect("run-1", ws)
        await manager.disconnect("run-1", ws)
        assert "run-1" not in manager._connections

    @pytest.mark.asyncio
    async def test_disconnect_cleans_up_empty_key(self, manager):
        """When last websocket disconnects, then the run_id key is removed."""
        ws1 = self._make_ws()
        ws2 = self._make_ws()
        await manager.connect("run-1", ws1)
        await manager.connect("run-1", ws2)
        await manager.disconnect("run-1", ws1)
        assert "run-1" in manager._connections  # ws2 still there
        await manager.disconnect("run-1", ws2)
        assert "run-1" not in manager._connections

    @pytest.mark.asyncio
    async def test_disconnect_unknown_run_is_noop(self, manager):
        """When disconnecting from unknown run, then no error is raised."""
        ws = self._make_ws()
        await manager.disconnect("nonexistent", ws)

    @pytest.mark.asyncio
    async def test_broadcast_sends_json_to_all(self, manager):
        """When broadcasting, then all connected clients receive the JSON message."""
        ws1 = self._make_ws()
        ws2 = self._make_ws()
        await manager.connect("run-1", ws1)
        await manager.connect("run-1", ws2)

        message = {"type": "progress", "percent": 50}
        await manager.broadcast("run-1", message)

        expected_json = json.dumps(message)
        ws1.send_text.assert_awaited_with(expected_json)
        ws2.send_text.assert_awaited_with(expected_json)

    @pytest.mark.asyncio
    async def test_broadcast_no_connections_is_noop(self, manager):
        """When broadcasting with no connections, then no error is raised."""
        await manager.broadcast("run-1", {"type": "test"})

    @pytest.mark.asyncio
    async def test_broadcast_handles_disconnected_client(self, manager):
        """When send_text raises, then the client is removed."""
        ws_good = self._make_ws()
        ws_bad = self._make_ws()
        ws_bad.send_text.side_effect = Exception("Connection closed")

        await manager.connect("run-1", ws_good)
        await manager.connect("run-1", ws_bad)

        await manager.broadcast("run-1", {"type": "test"})

        # Good client received the message
        ws_good.send_text.assert_awaited_once()
        # Bad client was cleaned up
        assert ws_bad not in manager._connections.get("run-1", set())

    @pytest.mark.asyncio
    async def test_broadcast_all_sends_to_all_runs(self, manager):
        """When broadcast_all is called, then all runs receive the message."""
        ws1 = self._make_ws()
        ws2 = self._make_ws()
        await manager.connect("run-1", ws1)
        await manager.connect("run-2", ws2)

        message = {"type": "system", "msg": "shutdown"}
        await manager.broadcast_all(message)

        expected_json = json.dumps(message)
        ws1.send_text.assert_awaited_with(expected_json)
        ws2.send_text.assert_awaited_with(expected_json)

    @pytest.mark.asyncio
    async def test_broadcast_all_no_connections_is_noop(self, manager):
        """When broadcast_all with no connections, then no error is raised."""
        await manager.broadcast_all({"type": "test"})

    @pytest.mark.asyncio
    async def test_multiple_clients_same_run(self, manager):
        """When multiple clients connect to same run, then both receive broadcasts."""
        ws1 = self._make_ws()
        ws2 = self._make_ws()
        await manager.connect("run-1", ws1)
        await manager.connect("run-1", ws2)

        assert len(manager._connections["run-1"]) == 2

        await manager.broadcast("run-1", {"count": 2})
        ws1.send_text.assert_awaited_once()
        ws2.send_text.assert_awaited_once()
