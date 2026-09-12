@echo off
title KBL AI Triad Debate Arena
echo ========================================================
echo   KBL AI Triad Debate Arena (Antigravity x GPT x Claude)
echo ========================================================
echo.
echo Starting Web Server at http://localhost:8000 ...
cd /d "%~dp0debate_arena"
start http://localhost:8000
C:\Users\user\anaconda3\python.exe -m uvicorn server:app --host 127.0.0.1 --port 8000
pause
