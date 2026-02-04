@echo off
echo Starting Market Screener Pro...
echo Please wait while the server initializes.
echo.

REM Start server in background? No, keep it foreground to see logs.
REM But we want to open browser too.

start "" "http://localhost:8000"
python screener_server.py

pause
