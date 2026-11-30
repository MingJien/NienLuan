@echo off
cd /d "%~dp0"
echo =========================================
echo  FRONTEND: http://127.0.0.1:5173
 echo =========================================
py -3 frontend\serve.py
if errorlevel 1 python frontend\serve.py
pause
