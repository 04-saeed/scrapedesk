@echo off
setlocal
rem Sets ScrapeDesk up the first time, then starts it.
cd /d "%~dp0"
set "PY=py -3"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul && goto :launch
set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul || goto :nopython
:launch
%PY% launch.py
set "RESULT=%ERRORLEVEL%"
pause
exit /b %RESULT%

:nopython
if not exist data\logs mkdir data\logs
echo No Python 3.11 or newer was found. > data\logs\setup.log
%PY% --version >> data\logs\setup.log 2>&1
echo ScrapeDesk needs Python 3.11 or newer.
echo Download it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
pause
exit /b 1
