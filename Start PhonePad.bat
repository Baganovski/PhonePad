@echo off
cd /d "%~dp0"
where pythonw >nul 2>&1
if %errorlevel%==0 (
  start "" pythonw server.py
  exit /b 0
)
where pyw >nul 2>&1
if %errorlevel%==0 (
  start "" pyw -3 server.py
  exit /b 0
)
echo PhonePad needs Python with pythonw.
pause
exit /b 1
