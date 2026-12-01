@echo off
title AlgoTrade AI - Real-Time React + FastAPI Terminal
echo ===========================================================
echo   🚀 STARTING ALGOTRADE AI (REAL-TIME WEBSOCKET EDITION)
echo ===========================================================
echo.
cd /d "%~dp0"
echo Running FastAPI + React WebSocket Terminal on http://localhost:8000 ...
echo Press Ctrl+C to stop.
echo.
py -m uvicorn api.main:app --host 0.0.0.0 --port 8000
pause
