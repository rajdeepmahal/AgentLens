"""
WebSocket API Router

Handles real-time progress updates for test runs.
"""
import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.services.progress_manager import progress_manager

router = APIRouter()
logger = logging.getLogger(__name__)


@router.websocket("/runs/{run_id}")
async def websocket_run_progress(websocket: WebSocket, run_id: str):
    """
    WebSocket endpoint for real-time test run progress.
    
    Connect to receive events:
    - run_started: Test run has started
    - scenario_started: A scenario has started
    - scenario_progress: Turn progress within a scenario
    - scenario_completed: A scenario has completed
    - run_completed: Test run has finished
    
    Example client usage:
        const ws = new WebSocket('ws://localhost:8000/ws/runs/{run_id}');
        ws.onmessage = (event) => {
            const data = JSON.parse(event.data);
            console.log(data.type, data);
        };
    """
    await progress_manager.connect(run_id, websocket)
    
    try:
        # Keep connection alive and handle any client messages
        while True:
            try:
                # Wait for client messages (ping/pong, etc.)
                data = await websocket.receive_text()
                
                # Handle ping
                if data == "ping":
                    await websocket.send_text("pong")
                    
            except WebSocketDisconnect:
                break
                
    except Exception as e:
        logger.error(f"WebSocket error for run {run_id}: {e}")
        
    finally:
        await progress_manager.disconnect(run_id, websocket)
