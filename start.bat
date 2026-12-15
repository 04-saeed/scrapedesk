@echo off
rem Sets ScrapeDesk up the first time, then starts it.
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul || goto :nopython
%PY% launch.py
pause
exit /b 0

:nopython
if not exist data\logs mkdir data\logs
echo No Python 3.11 or newer was found. > data\logs\setup.log
%PY% --version >> data\logs\setup.log 2>&1
echo ScrapeDesk needs Python 3.11 or newer.
echo Download it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
pause
exit /b 1
