"""
Tests for WebSocket API router.

Covers:
  1. Connect and disconnect lifecycle
  2. Ping/pong response
  3. Broadcast received by connected client
"""
import os
import sys
from unittest.mock import patch, AsyncMock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.services.progress_manager import progress_manager


# ═══════════════════════════════════════════════════════════════
# WEBSOCKET HANDLER TESTS
# ═══════════════════════════════════════════════════════════════


class TestWebSocketHandler:
    """Given the WebSocket endpoint, connection lifecycle and messaging should work."""

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from app.api.websocket import router
        from fastapi import FastAPI

        app = FastAPI()
        app.include_router(router, prefix="/ws")
        return TestClient(app)

    @pytest.fixture(autouse=True)
    def reset_connections(self):
        """Reset progress_manager connections between tests."""
        progress_manager._connections.clear()
        yield
        progress_manager._connections.clear()

    def test_connect_and_disconnect(self, client):
        """When a client connects then disconnects, then progress_manager is cleaned up."""
        with client.websocket_connect("/ws/runs/test-run") as ws:
            # Verify connection was registered
            assert "test-run" in progress_manager._connections
            assert len(progress_manager._connections["test-run"]) == 1

        # After disconnect, connection should be cleaned up
        conns = progress_manager._connections.get("test-run", set())
        assert len(conns) == 0

    def test_ping_pong_response(self, client):
        """When client sends 'ping', then server responds with 'pong'."""
        with client.websocket_connect("/ws/runs/test-run") as ws:
            ws.send_text("ping")
            response = ws.receive_text()
            assert response == "pong"

    def test_broadcast_received_by_client(self, client):
        """When a broadcast is sent, then the connected client receives it."""
        import asyncio
        import json

        with client.websocket_connect("/ws/runs/test-run") as ws:
            # Broadcast a message via progress_manager
            message = {"type": "scenario_completed", "testrail_id": 100}

            # Run broadcast in the event loop
            loop = asyncio.new_event_loop()
            try:
                loop.run_until_complete(progress_manager.broadcast("test-run", message))
            finally:
                loop.close()

            data = ws.receive_text()
            parsed = json.loads(data)
            assert parsed["type"] == "scenario_completed"
            assert parsed["testrail_id"] == 100
