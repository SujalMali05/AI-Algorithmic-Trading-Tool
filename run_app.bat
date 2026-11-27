@echo off
title AlgoTrade AI - Launching...
echo ===================================================
echo        🤖 STARTING ALGOTRADE AI (NSE EDITION)
echo ===================================================
echo.
cd /d "%~dp0"
echo Running Streamlit Web Dashboard on http://localhost:8501 ...
echo.
py -m streamlit run app.py
pause
