@echo off
echo ============================================
echo   AI BUSINESS STACK - Start
echo ============================================
echo.
echo Starting n8n (outreach engine)...
echo URL: http://localhost:5678
echo Press Ctrl+C to stop.
echo.
set npm_config_prefix=E:\npm-global
set npm_config_cache=E:\npm-cache
E:\npm-global\n8n.cmd start
